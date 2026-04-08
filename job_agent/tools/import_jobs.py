"""Load and validate jobs from jobs_inbox.json (Phase 1)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, ValidationError

from job_agent.config import Preferences, default_jobs_inbox_path


def _normalize_company_name(name: str) -> str:
    return " ".join(name.strip().split()).casefold()


class JobRecord(BaseModel):
    """Single vacancy from inbox JSON; `job_description` may also appear as `description` or `raw_jd`."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    company: str = Field(min_length=1)
    title: str = Field(min_length=1)
    job_description: str = Field(
        min_length=1,
        validation_alias=AliasChoices("job_description", "description", "raw_jd"),
    )
    job_url: str | None = None


def load_jobs_inbox(path: Path | str) -> list[JobRecord]:
    """Load JSON array from file and validate each item."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(
            f"Jobs inbox not found: {p.resolve()}\n"
            f"Create {p.name} (see docs/project.md) or pass a valid path."
        )

    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in jobs inbox {p}: {e}") from e

    if not isinstance(raw, list):
        raise ValueError(f"jobs_inbox.json must be a JSON array, got {type(raw).__name__}")

    records: list[JobRecord] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"Item at index {i} must be an object, got {type(item).__name__}")
        try:
            records.append(JobRecord.model_validate(item))
        except ValidationError as e:
            raise ValueError(f"jobs_inbox.json item at index {i} failed validation:\n{e}") from e

    return records


def filter_blacklisted(jobs: list[JobRecord], blacklist_companies: list[str]) -> list[JobRecord]:
    """Drop jobs whose `company` matches any blacklist name (case-insensitive, normalized whitespace)."""
    blocked = {_normalize_company_name(b) for b in blacklist_companies if b and str(b).strip()}
    if not blocked:
        return list(jobs)
    return [j for j in jobs if _normalize_company_name(j.company) not in blocked]


def import_jobs(
    path: Path | str | None = None,
    *,
    preferences: Preferences | None = None,
) -> list[JobRecord]:
    """Load `jobs_inbox.json`, validate, then remove companies listed in preferences blacklist (if any)."""
    inbox_path = Path(path) if path is not None else default_jobs_inbox_path()
    jobs = load_jobs_inbox(inbox_path)
    if preferences is not None and preferences.blacklist_companies:
        jobs = filter_blacklisted(jobs, preferences.blacklist_companies)
    return jobs
