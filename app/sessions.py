"""In-memory API session state: imported jobs + cursor (Phase 1)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from job_agent.tools.import_jobs import JobRecord

_lock = RLock()
_sessions: dict[str, ApiSession] = {}


@dataclass
class ApiSession:
    session_id: str
    jobs: list[JobRecord]
    jobs_inbox_path: Path
    preferences_path: Path | None
    next_index: int = 0


def create_session(
    *,
    jobs: list[JobRecord],
    jobs_inbox_path: Path,
    preferences_path: Path | None,
) -> ApiSession:
    sid = str(uuid.uuid4())
    sess = ApiSession(
        session_id=sid,
        jobs=list(jobs),
        jobs_inbox_path=jobs_inbox_path,
        preferences_path=preferences_path,
        next_index=0,
    )
    with _lock:
        _sessions[sid] = sess
    return sess


def get_session(session_id: str) -> ApiSession | None:
    with _lock:
        return _sessions.get(session_id)


def peek_batch(session_id: str, max_items: int) -> tuple[ApiSession | None, list[JobRecord]]:
    """Return the next batch without moving the cursor (caller advances on success)."""
    with _lock:
        sess = _sessions.get(session_id)
        if sess is None:
            return None, []
        n = max(0, max_items)
        batch = list(sess.jobs[sess.next_index : sess.next_index + n])
        return sess, batch


def advance_cursor(session_id: str, n: int) -> bool:
    """Move cursor by ``n`` (clamped); returns False if session is unknown."""
    with _lock:
        sess = _sessions.get(session_id)
        if sess is None:
            return False
        sess.next_index = min(sess.next_index + max(0, n), len(sess.jobs))
        return True
