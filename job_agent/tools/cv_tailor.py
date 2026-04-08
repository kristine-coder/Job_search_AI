"""Adapt base CV to a job description (Phase 1)."""

from __future__ import annotations

from job_agent.ollama_client import complete_text

_MAX_JD_CHARS = 12_000
_MAX_CV_CHARS = 24_000


def _truncate(text: str, limit: int) -> str:
    t = text.strip()
    if len(t) <= limit:
        return t
    return t[:limit] + "\n\n[... truncated ...]"


def tailor_cv(
    base_url: str,
    model: str,
    base_cv: str,
    job_description: str,
    tone: str = "formal",
) -> str:
    """
    Produce an adapted CV body as plain text.

    ``tone`` must be one of: formal, startup, technical (passed through to the prompt).
    """
    t = tone.strip().lower() if tone else "formal"
    if t not in ("formal", "startup", "technical"):
        t = "formal"

    cv = _truncate(base_cv, _MAX_CV_CHARS)
    jd = _truncate(job_description, _MAX_JD_CHARS)

    system = (
        "You rewrite CVs for specific job postings. "
        f"Target tone: {t}. "
        "Output only the revised CV as plain text (no JSON, no markdown fences). "
        "Keep facts truthful; rephrase and emphasize relevance to the job. "
        "Preserve a clear structure (e.g. SUMMARY, EXPERIENCE, SKILLS, EDUCATION)."
    )
    user = (
        "Base CV:\n```\n"
        f"{cv}\n"
        "```\n\nJob description:\n```\n"
        f"{jd}\n"
        "```\n\nRewrite the CV accordingly."
    )
    return complete_text(
        base_url,
        model,
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    ).strip()
