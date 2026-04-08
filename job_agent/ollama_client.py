"""HTTP client for Ollama chat (Phase 1) — httpx, retries, readable errors."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

__all__ = [
    "OllamaClientError",
    "complete_text",
    "complete_json",
    "ollama_chat",
    "ollama_reachable",
]


class OllamaClientError(Exception):
    """Raised when Ollama is unreachable, returns an error, or the response cannot be used."""


def _default_timeout() -> httpx.Timeout:
    return httpx.Timeout(connect=5.0, read=300.0, write=60.0, pool=5.0)


def _chat_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}/api/chat"


def _tags_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}/api/tags"


def ollama_reachable(base_url: str, *, timeout_seconds: float = 2.0) -> None:
    """
    Quick GET /api/tags to verify the daemon is up. Raises ``OllamaClientError`` if not.
    """
    url = _tags_url(base_url)
    t = httpx.Timeout(timeout_seconds)
    try:
        with httpx.Client(timeout=t) as client:
            r = client.get(url)
    except httpx.ConnectError as e:
        raise OllamaClientError(
            f"Cannot connect to Ollama at {base_url.rstrip('/')!r} "
            f"(GET {url})."
        ) from e
    except httpx.TimeoutException as e:
        raise OllamaClientError(
            f"Ollama health check timed out ({timeout_seconds}s) for {url!r}."
        ) from e
    except httpx.RequestError as e:
        raise OllamaClientError(f"Network error calling Ollama health URL {url!r}: {e}") from e

    if r.status_code != 200:
        raise OllamaClientError(_format_http_error(url, r))


def _extract_message_content(data: dict[str, Any]) -> str:
    msg = data.get("message")
    if not isinstance(msg, dict):
        raise OllamaClientError(
            "Ollama response missing 'message' object.\n"
            f"Raw keys: {list(data.keys())}. Is the server a compatible Ollama instance?"
        )
    content = msg.get("content")
    if not isinstance(content, str):
        raise OllamaClientError("Ollama response missing assistant text in message.content.")
    return content


def _strip_json_fences(text: str) -> str:
    s = text.strip()
    m = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", s, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return s


def _format_http_error(url: str, response: httpx.Response) -> str:
    body = (response.text or "").strip()
    snippet = body[:500] + ("…" if len(body) > 500 else "")
    return (
        f"Ollama HTTP {response.status_code} for POST {url}\n"
        f"Response: {snippet or '(empty body)'}"
    )


def _retryable_ollama_error(exc: OllamaClientError) -> bool:
    cause = exc.__cause__
    return isinstance(cause, (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout))


def ollama_chat(
    base_url: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    format_json: bool = False,
    timeout: httpx.Timeout | None = None,
) -> dict[str, Any]:
    """
    Single POST /api/chat. Use `complete_text` / `complete_json` for retries.

    `messages` items must be ``{"role": "user"|"system"|"assistant", "content": "..."}``.
    """
    url = _chat_url(base_url)
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
    }
    if format_json:
        payload["format"] = "json"

    t = timeout or _default_timeout()
    try:
        with httpx.Client(timeout=t) as client:
            r = client.post(url, json=payload)
    except httpx.ConnectError as e:
        raise OllamaClientError(
            f"Cannot connect to Ollama at {base_url.rstrip('/')!r}.\n"
            "Start the server (e.g. `ollama serve`) or set OLLAMA_HOST / ollama_base_url."
        ) from e
    except httpx.TimeoutException as e:
        kind = "connect" if isinstance(e, httpx.ConnectTimeout) else "read/write"
        raise OllamaClientError(
            f"Ollama {kind} timeout talking to {base_url.rstrip('/')!r}.\n"
            "If the model is loading or the prompt is large, wait and retry; "
            "otherwise check that Ollama is running."
        ) from e
    except httpx.RequestError as e:
        raise OllamaClientError(
            f"Network error calling Ollama at {base_url.rstrip('/')!r}: {e}"
        ) from e

    if r.status_code != 200:
        raise OllamaClientError(_format_http_error(url, r))

    try:
        data = r.json()
    except json.JSONDecodeError as e:
        raise OllamaClientError(
            f"Ollama returned non-JSON body from {url}.\n{(r.text or '')[:400]}"
        ) from e

    if not isinstance(data, dict):
        raise OllamaClientError("Ollama returned a JSON value that is not an object.")
    return data


def complete_text(
    base_url: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    timeout: httpx.Timeout | None = None,
    max_retries: int = 2,
) -> str:
    """Run chat completion; retry on connection/read timeouts and connection errors."""
    attempts = max(0, max_retries) + 1
    last: OllamaClientError | None = None
    for attempt in range(attempts):
        try:
            data = ollama_chat(base_url, model, messages, format_json=False, timeout=timeout)
            return _extract_message_content(data)
        except OllamaClientError as e:
            last = e
            if _retryable_ollama_error(e) and attempt + 1 < attempts:
                continue
            raise
    assert last is not None
    raise last


def complete_json(
    base_url: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    timeout: httpx.Timeout | None = None,
    max_retries: int = 2,
) -> dict[str, Any] | list[Any]:
    """
    Chat with ``format: json`` and parse the assistant message as JSON.

    Strips common ```json ... ``` wrappers if the model adds them anyway.
    """
    attempts = max(0, max_retries) + 1
    for attempt in range(attempts):
        try:
            data = ollama_chat(base_url, model, messages, format_json=True, timeout=timeout)
            text = _strip_json_fences(_extract_message_content(data))
            try:
                return json.loads(text)
            except json.JSONDecodeError as e:
                raise OllamaClientError(
                    "Model returned text that is not valid JSON (even after stripping fences).\n"
                    f"First 400 chars: {text[:400]!r}"
                ) from e
        except OllamaClientError as e:
            if _retryable_ollama_error(e) and attempt + 1 < attempts:
                continue
            raise
