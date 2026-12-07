"""Optional LLM provider.

The service works with no API key. If one is configured (any OpenAI-compatible
chat completions endpoint), the chatbot uses it for freer conversation but still
feeds it the same retrieved, sourced context and the same safety rules, and falls
back to the offline engine on any error. Nothing in the product depends on a
third-party key being present.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from app.settings import Settings

log = logging.getLogger(__name__)


def complete(settings: Settings, messages: list[dict], timeout: float = 20.0) -> str | None:
    if not settings.llm_enabled:
        return None
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {"model": settings.llm_model, "messages": messages, "temperature": 0.3, "max_tokens": 600}
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.llm_api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return payload["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError, TimeoutError) as error:
        log.warning("LLM call failed, falling back to the offline engine: %s", error)
        return None
