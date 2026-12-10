"""Optional LLM provider.

The service works with no API key. If one is configured (any OpenAI-compatible
chat completions endpoint), the chatbot uses it for freer conversation but still
feeds it the same retrieved, sourced context and the same safety rules, and falls
back to the offline engine on any error. Nothing in the product depends on a
third-party key being present.

A failure here used to be silent: the request threw, the warning went to a log
nobody reads, and the answer came back looking like a normal grounded answer. It
now returns the reason, the caller puts it in the response, and /health reports
it, so "configured but never used" cannot pass for working.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass

from app.settings import Settings

log = logging.getLogger(__name__)

# Groq sits behind Cloudflare, and Cloudflare blocks the default "Python-urllib/x.y"
# User-Agent from datacentre addresses with a 403 "Error 1010: browser_signature_banned".
# That looks exactly like a bad key, so it went undiagnosed. Identify the client
# honestly instead of impersonating a browser: a real product name and URL is enough
# to pass the managed rule.
USER_AGENT = "healthy-life-ai/0.1 (+https://github.com/ahmedelwesify/healthy-life-ai)"


@dataclass
class LLMResult:
    text: str | None = None
    error: str | None = None
    status: int | None = None
    url: str | None = None


@dataclass
class _LastError:
    error: str | None = None
    status: int | None = None
    url: str | None = None
    at: str | None = None


_last_error = _LastError()


def endpoint(base_url: str) -> str:
    """The chat completions URL, whether the base was given with or without the path.

    People paste either "https://api.groq.com/openai/v1" or the full
    ".../chat/completions"; appending blindly would produce ".../chat/completions/
    chat/completions" and a 404 that looks like a broken key.
    """

    base = (base_url or "").rstrip("/")
    if not base:
        return ""
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def last_error() -> dict:
    return {"error": _last_error.error, "status": _last_error.status, "url": _last_error.url, "at": _last_error.at}


def _record(error: str | None, status: int | None, url: str) -> None:
    from datetime import datetime

    _last_error.error = error
    _last_error.status = status
    _last_error.url = url
    _last_error.at = datetime.now().isoformat(timespec="seconds") if error else None


def _post(url: str, payload: dict, api_key: str, timeout: float) -> tuple[str | None, str | None, int | None]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
            status = getattr(response, "status", 200)
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = error.read().decode("utf-8", "replace")[:500]
        except Exception:  # pragma: no cover - the body is best effort
            detail = ""
        return None, f"HTTP {error.code}: {detail or error.reason}", error.code
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return None, f"{type(error).__name__}: {error}", None

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None, f"response was not JSON: {body[:200]}", status

    choice = (data.get("choices") or [{}])[0] if isinstance(data.get("choices"), list) else {}
    message = choice.get("message") or {}
    text = (message.get("content") or "").strip()
    if not text:
        # Reasoning models can return their text under another key, and an empty
        # content with a 200 is otherwise indistinguishable from "no answer".
        text = (message.get("reasoning_content") or message.get("reasoning") or "").strip()
    if not text:
        return None, f"empty answer: {json.dumps(data)[:300]}", status
    return text, None, status


def complete(settings: Settings, messages: list[dict], timeout: float = 20.0) -> LLMResult:
    if not settings.llm_enabled:
        return LLMResult(error="not configured")

    url = endpoint(settings.llm_base_url)
    # max_completion_tokens is the current parameter; Groq and OpenAI both accept
    # it, and the older max_tokens is kept as the fallback for endpoints that
    # have not moved yet.
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": 0.3,
        "max_completion_tokens": 600,
    }
    text, error, status = _post(url, payload, settings.llm_api_key, timeout)
    if error and status == 403 and ("1010" in error or "browser_signature_banned" in error):
        # Cloudflare refused the client itself, before the key was ever checked.
        # Say so, otherwise the 403 reads as an auth problem and sends people to
        # re-issue keys that were never wrong.
        error = f"{error} (Cloudflare blocked the client signature, not the key; check the User-Agent)"
    if error and status == 400 and "max_completion_tokens" in error:
        payload.pop("max_completion_tokens", None)
        payload["max_tokens"] = 600
        text, error, status = _post(url, payload, settings.llm_api_key, timeout)

    if text:
        _record(None, status, url)
        return LLMResult(text=text, status=status, url=url)

    log.error("LLM call failed (%s %s): %s", url, status, error)
    _record(error or "unknown error", status, url)
    return LLMResult(error=error or "unknown error", status=status, url=url)
