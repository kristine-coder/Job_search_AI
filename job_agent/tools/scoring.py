"""CV vs job description match scoring via LLM (Phase 1)."""

from __future__ import annotations

from typing import Any

import json
from pydantic import BaseModel, Field, ValidationError

from job_agent.ollama_client import OllamaClientError, complete_json


class MatchScore(BaseModel):
    """Structured match result from the model."""

    score: int = Field(ge=0, le=100)
    reasons: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)


_MAX_JD_CHARS = 12_000


def _truncate_jd(job_description: str) -> str:
    t = job_description.strip()
    if len(t) <= _MAX_JD_CHARS:
        return t
    return t[:_MAX_JD_CHARS] + "\n\n[... job description truncated ...]"


def _normalize_score_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """Tolerate minor key variants from the model."""
    lower = {str(k).lower().strip().replace(" ", "_"): v for k, v in raw.items()}
    if "score" not in lower and "match_score" in lower:
        lower["score"] = lower["match_score"]
    for alt in ("reason", "reasoning"):
        if "reasons" not in lower and alt in lower and isinstance(lower[alt], list):
            lower["reasons"] = lower[alt]
    if "missing_skills" not in lower:
        for alt in ("missing", "gaps", "skill_gaps"):
            if alt in lower and isinstance(lower[alt], list):
                lower["missing_skills"] = lower[alt]
                break
    return lower


def score_match(
    base_url: str,
    model: str,
    cv_text: str,
    job_description: str,
) -> MatchScore:
    """
    Return a validated match score and explanations using Ollama JSON mode.

    On unparseable model JSON, raises ``OllamaClientError`` or ``ValueError``.
    """
    jd = _truncate_jd(job_description)
    system = (
        "You are an expert recruiter. Compare the candidate CV to the job description. "
        "Respond with a single JSON object only, no markdown, with keys exactly: "
        '"score" (integer 0-100), "reasons" (array of short strings), '
        '"missing_skills" (array of short strings for important gaps).'
    )
    user = (
        "CV:\n```\n"
        f"{cv_text.strip()}\n"
        "```\n\nJob description:\n```\n"
        f"{jd}\n"
        "```\n"
    )
    raw = complete_json(
        base_url,
        model,
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object for match score, got {type(raw).__name__}")
    normalized = _normalize_score_dict(raw)
    try:
        return MatchScore.model_validate(normalized)
    except ValidationError as e:
        raise OllamaClientError(
            "Model JSON did not match expected match schema.\n"
            f"Normalized payload: {json.dumps(normalized)[:600]!s}\n{e}"
        ) from e
