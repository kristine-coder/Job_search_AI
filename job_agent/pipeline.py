"""Serial pipeline: load config → import → score → filter → tailor → persist (Phase 1)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from job_agent.config import (
    Preferences,
    default_applications_db_path,
    default_jobs_inbox_path,
    effective_ollama_base_url,
    load_preferences,
    project_root,
)
from job_agent.db import connect, init_db, insert_application
from job_agent.ollama_client import OllamaClientError
from job_agent.tools.cv_tailor import tailor_cv
from job_agent.tools.import_jobs import JobRecord, import_jobs
from job_agent.tools.scoring import score_match


def default_cv_path() -> Path:
    return project_root() / "data" / "my_cv.txt"


@dataclass
class JobOutcome:
    company: str
    title: str
    job_url: str | None
    skipped: bool
    skip_reason: str | None
    match_score: int | None
    reasons: list[str]
    missing_skills: list[str]
    tailored_cv: str | None
    db_id: int | None
    job_index: int


@dataclass
class RunSessionResult:
    session_id: str
    preferences: Preferences
    jobs_inbox_path: Path
    cv_path: Path
    outcomes: list[JobOutcome]
    db_path: Path

    @property
    def drafts_for_approval(self) -> list[JobOutcome]:
        return [
            o
            for o in self.outcomes
            if (not o.skipped) and o.db_id is not None and o.tailored_cv
        ]


def run_session(
    *,
    preferences_path: Path | str | None = None,
    jobs_inbox_path: Path | str | None = None,
    cv_path: Path | str | None = None,
    db_path: Path | str | None = None,
    max_items: int = 20,
    tone: str = "formal",
    match_threshold: int | None = None,
    session_id: str | None = None,
    prepared_jobs: Sequence[JobRecord] | None = None,
) -> RunSessionResult:
    """
    Import jobs, score with Ollama, drop below-threshold matches, tailor CV, persist drafts.

    Does not mark applications ``sent`` or export files — that is CLI/API approval only.

    When ``prepared_jobs`` is set (e.g. API session batch), inbox import is skipped and that
    sequence is used instead (still capped by ``max_items``). ``session_id`` may be fixed for
    API runs so rows group under one id.
    """
    sid = session_id or str(uuid.uuid4())
    prefs = load_preferences(preferences_path)
    inbox = Path(jobs_inbox_path) if jobs_inbox_path is not None else default_jobs_inbox_path()
    cv_p = Path(cv_path) if cv_path is not None else default_cv_path()
    db_file = Path(db_path) if db_path is not None else default_applications_db_path()
    threshold = prefs.match_threshold if match_threshold is None else match_threshold

    if not cv_p.is_file():
        raise FileNotFoundError(
            f"Base CV not found: {cv_p.resolve()}\n"
            "Add data/my_cv.txt or pass --cv."
        )

    cv_text = cv_p.read_text(encoding="utf-8")
    if prepared_jobs is not None:
        jobs = list(prepared_jobs)[: max(0, max_items)]
    else:
        jobs = import_jobs(inbox, preferences=prefs)[: max(0, max_items)]

    base_url = effective_ollama_base_url(prefs)
    model = prefs.ollama_model

    conn = connect(db_file)
    init_db(conn)

    outcomes: list[JobOutcome] = []

    for idx, job in enumerate(jobs):
        try:
            m = score_match(base_url, model, cv_text, job.job_description)
        except (OllamaClientError, ValueError) as e:
            outcomes.append(
                JobOutcome(
                    company=job.company,
                    title=job.title,
                    job_url=job.job_url,
                    skipped=True,
                    skip_reason=str(e),
                    match_score=None,
                    reasons=[],
                    missing_skills=[],
                    tailored_cv=None,
                    db_id=None,
                    job_index=idx,
                )
            )
            continue

        if m.score < threshold:
            outcomes.append(
                JobOutcome(
                    company=job.company,
                    title=job.title,
                    job_url=job.job_url,
                    skipped=True,
                    skip_reason=f"below match threshold ({m.score} < {threshold})",
                    match_score=m.score,
                    reasons=list(m.reasons),
                    missing_skills=list(m.missing_skills),
                    tailored_cv=None,
                    db_id=None,
                    job_index=idx,
                )
            )
            continue

        try:
            tailored = tailor_cv(
                base_url, model, cv_text, job.job_description, tone=tone
            )
        except (OllamaClientError, ValueError) as e:
            outcomes.append(
                JobOutcome(
                    company=job.company,
                    title=job.title,
                    job_url=job.job_url,
                    skipped=True,
                    skip_reason=f"tailor failed: {e}",
                    match_score=m.score,
                    reasons=list(m.reasons),
                    missing_skills=list(m.missing_skills),
                    tailored_cv=None,
                    db_id=None,
                    job_index=idx,
                )
            )
            continue

        notes_blob = " | ".join(m.reasons[:5]) if m.reasons else None
        db_id = insert_application(
            conn,
            company=job.company,
            title=job.title,
            job_url=job.job_url,
            match_score=m.score,
            status="draft",
            cv_version="base",
            notes=notes_blob,
            session_id=sid,
            tailored_cv=tailored,
            raw_jd=job.job_description,
        )

        outcomes.append(
            JobOutcome(
                company=job.company,
                title=job.title,
                job_url=job.job_url,
                skipped=False,
                skip_reason=None,
                match_score=m.score,
                reasons=list(m.reasons),
                missing_skills=list(m.missing_skills),
                tailored_cv=tailored,
                db_id=db_id,
                job_index=idx,
            )
        )

    conn.close()

    return RunSessionResult(
        session_id=sid,
        preferences=prefs,
        jobs_inbox_path=inbox,
        cv_path=cv_p,
        outcomes=outcomes,
        db_path=db_file,
    )
