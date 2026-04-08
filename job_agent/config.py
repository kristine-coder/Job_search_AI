"""Pydantic models and loading for preferences.json and paths (Phase 1)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


def project_root() -> Path:
    """Repository root (folder containing `job_agent/`)."""
    return Path(__file__).resolve().parent.parent


def default_preferences_path() -> Path:
    return project_root() / "data" / "preferences.json"


def default_jobs_inbox_path() -> Path:
    return project_root() / "data" / "jobs_inbox.json"


def default_applications_db_path() -> Path:
    return project_root() / "data" / "applications.db"


class Preferences(BaseModel):
    """User job-search and LLM settings; mirrors `data/preferences.json` / docs section 5.1."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    job_titles: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    salary_min: int | None = None
    salary_currency: str = "USD"
    industries: list[str] = Field(default_factory=list)
    blacklist_companies: list[str] = Field(default_factory=list)
    match_threshold: int = Field(70, ge=0, le=100, description="Minimum match score (0–100).")
    max_applications_per_day: int = Field(ge=0, default=10)
    auto_send: bool = False
    notify_email: str = ""
    languages: list[str] = Field(default_factory=list)
    llm_backend: str = "ollama"
    ollama_model: str = Field(min_length=1)
    ollama_base_url: str = Field(min_length=1)

    @field_validator("ollama_base_url")
    @classmethod
    def normalize_base_url(cls, v: str) -> str:
        u = v.strip().rstrip("/")
        if not u.startswith(("http://", "https://")):
            raise ValueError("ollama_base_url must start with http:// or https://")
        return u

    @field_validator("blacklist_companies", "job_titles", "locations", "industries", "languages")
    @classmethod
    def strip_list_strings(cls, v: list[str]) -> list[str]:
        return [s.strip() for s in v if isinstance(s, str) and s.strip()]


def load_preferences(
    path: Path | str | None = None,
    *,
    load_env: bool = True,
) -> Preferences:
    """Load and validate preferences JSON. When `load_env` is True, loads `.env` first (for overrides)."""
    if load_env:
        load_dotenv(project_root() / ".env")

    p = Path(path) if path is not None else default_preferences_path()
    if not p.is_file():
        msg = (
            f"Preferences file not found: {p.resolve()}\n"
            f"Create it (see docs/project.md section 5.1) or pass an explicit path."
        )
        raise FileNotFoundError(msg)

    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in preferences file {p}: {e}") from e

    try:
        return Preferences.model_validate(raw)
    except ValidationError as e:
        raise ValueError(f"preferences.json failed validation ({p}):\n{e}") from e


def effective_ollama_base_url(prefs: Preferences) -> str:
    """Base URL for Ollama: `OLLAMA_HOST` from the environment overrides `ollama_base_url`."""
    env = (os.getenv("OLLAMA_HOST") or "").strip()
    if env:
        u = env.rstrip("/")
        if not u.startswith(("http://", "https://")):
            raise ValueError("OLLAMA_HOST must start with http:// or https://")
        return u
    return prefs.ollama_base_url.rstrip("/")


def resolve_ollama_base_url_for_health() -> str:
    """
    Best-effort Ollama URL for probes: `.env` / `OLLAMA_HOST`, else preferences,
    else ``http://127.0.0.1:11434``.
    """
    load_dotenv(project_root() / ".env")
    env = (os.getenv("OLLAMA_HOST") or "").strip()
    if env:
        u = env.rstrip("/")
        if u.startswith(("http://", "https://")):
            return u
    try:
        prefs = load_preferences(load_env=False)
        return effective_ollama_base_url(prefs)
    except (FileNotFoundError, ValueError):
        return "http://127.0.0.1:11434"
