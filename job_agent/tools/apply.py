"""Application send / export — only after explicit approval (Phase 1)."""

from __future__ import annotations

import re
from pathlib import Path

from job_agent.config import project_root


def default_exports_dir() -> Path:
    return project_root() / "data" / "exports"


def export_tailored_cv(
    *,
    session_id: str,
    app_id: int,
    company: str,
    title: str,
    tailored_cv: str,
    export_dir: Path | None = None,
) -> Path:
    """
    Persist approved tailored CV to disk for manual send (Phase 1).

    Returns the path written.
    """
    root = Path(export_dir) if export_dir is not None else default_exports_dir()
    safe_session = re.sub(r"[^\w\-]+", "_", session_id)[:64]
    safe_company = re.sub(r"[^\w\-]+", "_", company)[:80]
    out_dir = root / safe_session
    out_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{app_id}_{safe_company}_{re.sub(r'[^\w\-]+', '_', title)[:60]}.txt"
    path = out_dir / fname
    path.write_text(tailored_cv, encoding="utf-8")
    return path
