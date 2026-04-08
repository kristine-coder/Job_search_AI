"""FastAPI app — health, sessions, pipeline run, drafts, approval (Phase 1)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.sessions import advance_cursor, create_session, get_session, peek_batch
from job_agent.config import (
    default_applications_db_path,
    default_jobs_inbox_path,
    load_preferences,
    resolve_ollama_base_url_for_health,
)
from job_agent.db import connect, get_application, init_db, list_applications, update_application
from job_agent.ollama_client import OllamaClientError, ollama_reachable
from job_agent.pipeline import run_session
from job_agent.tools.apply import export_tailored_cv
from job_agent.tools.import_jobs import import_jobs

app = FastAPI(title="Job Search AI", version="0.1.0")

MAX_RUN_ITEMS = 10
DEFAULT_RUN_ITEMS = 3


def _require_local_or_api_key(request: Request) -> None:
    """
    Local-only by default (loopback). If ``JOB_SEARCH_API_KEY`` is set, requests may also
    authenticate with header ``X-API-Key``.
    """
    expected = (os.getenv("JOB_SEARCH_API_KEY") or "").strip()
    if expected and request.headers.get("x-api-key") == expected:
        return
    client = request.client
    host = (client.host if client else "") or ""
    if host in ("127.0.0.1", "::1"):
        return
    if host == "localhost":
        return
    raise HTTPException(
        status_code=403,
        detail=(
            "Forbidden: only loopback clients are allowed, unless the server sets "
            "JOB_SEARCH_API_KEY and the client sends a matching X-API-Key header."
        ),
    )


@app.middleware("http")
async def enforce_local_or_key(request: Request, call_next):
    if request.url.path == "/health":
        return await call_next(request)
    if request.method == "OPTIONS":
        return await call_next(request)
    try:
        _require_local_or_api_key(request)
    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content={"detail": e.detail})
    return await call_next(request)


@app.get("/health")
def health() -> dict[str, str]:
    base = resolve_ollama_base_url_for_health()
    try:
        ollama_reachable(base, timeout_seconds=2.0)
    except OllamaClientError as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "ollama": "unreachable",
                "ollama_base_url": base,
                "detail": str(e),
            },
        )
    return {
        "status": "ok",
        "ollama": "reachable",
        "ollama_base_url": base,
    }


class CreateSessionBody(BaseModel):
    preferences_path: str | None = None
    jobs_inbox_path: str | None = None


class CreateSessionResponse(BaseModel):
    session_id: str
    job_count: int


class RunSessionBody(BaseModel):
    max_items: int = Field(default=DEFAULT_RUN_ITEMS, ge=1, le=MAX_RUN_ITEMS)
    tone: Literal["formal", "startup", "technical"] = "formal"
    cv_path: str | None = None
    db_path: str | None = None


class RunSessionResponse(BaseModel):
    session_id: str
    batch_size: int
    jobs_inbox_path: str
    cv_path: str
    db_path: str
    draft_db_ids: list[int]
    skipped: list[dict[str, str | int | None]]


class DraftRowOut(BaseModel):
    id: int
    applied_at: str
    company: str
    title: str
    job_url: str | None
    match_score: int | None
    status: str
    session_id: str | None
    tailored_cv: str | None


class ApproveResponse(BaseModel):
    status: str
    exported_path: str


@app.post("/v1/sessions", response_model=CreateSessionResponse)
def post_sessions(body: CreateSessionBody) -> CreateSessionResponse:
    try:
        prefs_path = Path(body.preferences_path) if body.preferences_path else None
        prefs = load_preferences(prefs_path)
        inbox_path = (
            Path(body.jobs_inbox_path) if body.jobs_inbox_path else default_jobs_inbox_path()
        )
        jobs = import_jobs(inbox_path, preferences=prefs)
    except (FileNotFoundError, ValueError, OSError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    sess = create_session(
        jobs=jobs,
        jobs_inbox_path=inbox_path,
        preferences_path=prefs_path,
    )
    return CreateSessionResponse(session_id=sess.session_id, job_count=len(jobs))


@app.post("/v1/sessions/{session_id}/run", response_model=RunSessionResponse)
def post_session_run(session_id: str, body: RunSessionBody) -> RunSessionResponse:
    sess, batch = peek_batch(session_id, body.max_items)
    if sess is None:
        raise HTTPException(status_code=404, detail="Unknown session_id")

    if not batch:
        raise HTTPException(
            status_code=400,
            detail="No jobs left in this session (cursor at end). Create a new session or increase inbox.",
        )

    try:
        result = run_session(
            preferences_path=sess.preferences_path,
            jobs_inbox_path=sess.jobs_inbox_path,
            cv_path=body.cv_path,
            db_path=body.db_path,
            max_items=len(batch),
            tone=body.tone,
            session_id=sess.session_id,
            prepared_jobs=batch,
        )
    except (FileNotFoundError, ValueError, OSError, OllamaClientError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    advance_cursor(session_id, len(batch))

    drafts = [o.db_id for o in result.outcomes if o.db_id is not None and not o.skipped]
    skipped: list[dict[str, str | int | None]] = []
    for o in result.outcomes:
        if o.skipped:
            skipped.append(
                {
                    "company": o.company,
                    "title": o.title,
                    "reason": o.skip_reason or "",
                    "match_score": o.match_score,
                }
            )

    return RunSessionResponse(
        session_id=result.session_id,
        batch_size=len(batch),
        jobs_inbox_path=str(result.jobs_inbox_path),
        cv_path=str(result.cv_path),
        db_path=str(result.db_path),
        draft_db_ids=drafts,
        skipped=skipped,
    )


@app.get("/v1/sessions/{session_id}/drafts", response_model=list[DraftRowOut])
def get_session_drafts(session_id: str) -> list[DraftRowOut]:
    db_file = default_applications_db_path()
    conn = connect(db_file)
    init_db(conn)
    rows = list_applications(conn, session_id=session_id)
    conn.close()

    if not rows and get_session(session_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Unknown session_id: no in-memory session and no database rows for this id.",
        )

    return [
        DraftRowOut(
            id=r.id,
            applied_at=r.applied_at,
            company=r.company,
            title=r.title,
            job_url=r.job_url,
            match_score=r.match_score,
            status=r.status,
            session_id=r.session_id,
            tailored_cv=r.tailored_cv,
        )
        for r in rows
    ]


@app.post("/v1/applications/{db_id}/approve", response_model=ApproveResponse)
def post_application_approve(db_id: int) -> ApproveResponse:
    db_file = default_applications_db_path()
    conn = connect(db_file)
    init_db(conn)
    row = get_application(conn, db_id)
    if row is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Unknown application id")

    if row.status == "sent":
        conn.close()
        raise HTTPException(status_code=400, detail="Application is already marked sent.")

    if row.status not in ("draft", "ready_for_review"):
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve from status {row.status!r}.",
        )

    if not (row.tailored_cv and row.tailored_cv.strip()):
        conn.close()
        raise HTTPException(status_code=400, detail="No tailored CV stored for this row.")

    update_application(conn, db_id, status="sent")
    conn.close()

    out_path = export_tailored_cv(
        session_id=row.session_id or "no-session",
        app_id=db_id,
        company=row.company,
        title=row.title,
        tailored_cv=row.tailored_cv,
    )
    return ApproveResponse(status="sent", exported_path=str(out_path))
