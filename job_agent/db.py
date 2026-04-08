"""SQLite init and CRUD for applications (Phase 1)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from job_agent.config import default_applications_db_path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    applied_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    job_url TEXT,
    match_score INTEGER,
    status TEXT DEFAULT 'draft',
    cv_version TEXT,
    notes TEXT,
    session_id TEXT,
    tailored_cv TEXT,
    raw_jd TEXT
);
"""


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open SQLite DB with row factory; creates parent dirs if needed."""
    path = Path(db_path) if db_path is not None else default_applications_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create `applications` table if missing (idempotent)."""
    conn.executescript(_SCHEMA)
    conn.commit()


@dataclass
class ApplicationRow:
    id: int
    applied_at: str
    company: str
    title: str
    job_url: str | None
    match_score: int | None
    status: str
    cv_version: str | None
    notes: str | None
    session_id: str | None
    tailored_cv: str | None
    raw_jd: str | None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> ApplicationRow:
        return cls(
            id=row["id"],
            applied_at=str(row["applied_at"]),
            company=row["company"],
            title=row["title"],
            job_url=row["job_url"],
            match_score=row["match_score"],
            status=row["status"],
            cv_version=row["cv_version"],
            notes=row["notes"],
            session_id=row["session_id"],
            tailored_cv=row["tailored_cv"],
            raw_jd=row["raw_jd"],
        )


def insert_application(
    conn: sqlite3.Connection,
    *,
    company: str,
    title: str,
    job_url: str | None = None,
    match_score: int | None = None,
    status: str = "draft",
    cv_version: str | None = None,
    notes: str | None = None,
    session_id: str | None = None,
    tailored_cv: str | None = None,
    raw_jd: str | None = None,
) -> int:
    """Insert one row; returns new primary key."""
    cur = conn.execute(
        """
        INSERT INTO applications (
            company, title, job_url, match_score, status,
            cv_version, notes, session_id, tailored_cv, raw_jd
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            company,
            title,
            job_url,
            match_score,
            status,
            cv_version,
            notes,
            session_id,
            tailored_cv,
            raw_jd,
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def get_application(conn: sqlite3.Connection, app_id: int) -> ApplicationRow | None:
    cur = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,))
    row = cur.fetchone()
    return ApplicationRow.from_row(row) if row else None


def list_applications(
    conn: sqlite3.Connection,
    *,
    session_id: str | None = None,
    status: str | None = None,
    limit: int | None = None,
) -> list[ApplicationRow]:
    """List rows, newest first by id; optional filters."""
    q = "SELECT * FROM applications WHERE 1=1"
    params: list[Any] = []
    if session_id is not None:
        q += " AND session_id = ?"
        params.append(session_id)
    if status is not None:
        q += " AND status = ?"
        params.append(status)
    q += " ORDER BY id DESC"
    if limit is not None:
        q += " LIMIT ?"
        params.append(limit)
    cur = conn.execute(q, params)
    return [ApplicationRow.from_row(r) for r in cur.fetchall()]


def update_application(
    conn: sqlite3.Connection,
    app_id: int,
    *,
    status: str | None = None,
    match_score: int | None = None,
    tailored_cv: str | None = None,
    notes: str | None = None,
    cv_version: str | None = None,
    job_url: str | None = None,
    raw_jd: str | None = None,
    session_id: str | None = None,
) -> bool:
    """Patch known columns; returns True if a row was updated."""
    fields: dict[str, Any] = {}
    if status is not None:
        fields["status"] = status
    if match_score is not None:
        fields["match_score"] = match_score
    if tailored_cv is not None:
        fields["tailored_cv"] = tailored_cv
    if notes is not None:
        fields["notes"] = notes
    if cv_version is not None:
        fields["cv_version"] = cv_version
    if job_url is not None:
        fields["job_url"] = job_url
    if raw_jd is not None:
        fields["raw_jd"] = raw_jd
    if session_id is not None:
        fields["session_id"] = session_id
    if not fields:
        return False
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [app_id]
    cur = conn.execute(f"UPDATE applications SET {set_clause} WHERE id = ?", values)
    conn.commit()
    return cur.rowcount > 0


def delete_application(conn: sqlite3.Connection, app_id: int) -> bool:
    cur = conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    conn.commit()
    return cur.rowcount > 0
