"""Caller authentication and a request rate limit.

The service has no user accounts of its own. It is called by the app with one
shared key in the ``X-API-Key`` header (``HLAI_API_KEY``). Two rules keep that
simple and safe:

* When a key is configured, every endpoint except ``/health`` and the docs needs
  it. A missing or wrong key is a 401.
* When no key is configured, the service only answers in a local environment.
  Anywhere else it answers 503 with the variable to set, so a deployed copy
  cannot be left open by forgetting a setting.

The key is a gate, not a secret in the browser sense: if the Angular app calls
the service directly the key travels with it. Treat it as a way to keep
strangers out and to be able to rotate access, and put the service behind the
backend if it ever needs real per-user authorisation.
"""

from __future__ import annotations

import hmac
import logging
import re
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

log = logging.getLogger(__name__)

# The container healthcheck and the generated docs answer without a key.
OPEN_PATHS = ("/health", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")


def _client_id(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class ApiKeyMiddleware(BaseHTTPMiddleware):
    """Refuses any request that does not carry the service key."""

    def __init__(self, app, api_key: str, env: str) -> None:
        super().__init__(app)
        self.api_key = api_key
        self.env = env

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS" or request.url.path in OPEN_PATHS:
            return await call_next(request)

        if not self.api_key:
            if self.env == "local":
                return await call_next(request)
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "This service is not configured for public use. Set HLAI_API_KEY and send it "
                    "in the X-API-Key header."
                },
            )

        supplied = request.headers.get("x-api-key", "")
        if not hmac.compare_digest(supplied, self.api_key):
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing or wrong API key. Send it in the X-API-Key header."},
            )
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """A fixed one-minute window per client address.

    Cheap protection for the expensive endpoints (a photo costs seconds of CPU,
    a voice clip costs a transcription): one caller cannot occupy the service.
    Set HLAI_RATE_LIMIT_PER_MIN=0 to turn it off.
    """

    def __init__(self, app, per_minute: int) -> None:
        super().__init__(app)
        self.per_minute = per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        if self.per_minute <= 0 or request.method == "OPTIONS" or request.url.path in OPEN_PATHS:
            return await call_next(request)

        client = _client_id(request)
        now = time.monotonic()
        window = self._hits[client]
        while window and now - window[0] > 60.0:
            window.popleft()

        if len(window) >= self.per_minute:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests in a minute. Try again shortly."},
                headers={"Retry-After": "60"},
            )

        window.append(now)
        # Keep the map from growing forever when many addresses arrive once.
        if len(self._hits) > 4096:
            for key in [k for k, v in self._hits.items() if not v]:
                self._hits.pop(key, None)
        return await call_next(request)


# The caller's user id, sent in X-User-Id. The service keeps every row keyed by
# it, so two callers never share a food, water or weight log.
USER_ID_HEADER = "X-User-Id"
_USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:@-]{1,128}$")


def current_user(request: Request) -> str:
    """The caller's user id, or "" for the shared anonymous bucket.

    An id that is present but not a plain identifier is refused rather than
    cleaned up: it is a bug in the caller, and a quietly rewritten id could
    land someone else's rows in the wrong bucket.
    """

    raw = request.headers.get(USER_ID_HEADER, "").strip()
    if not raw:
        return ""
    if not _USER_ID_PATTERN.match(raw):
        raise HTTPException(
            status_code=400,
            detail=f"{USER_ID_HEADER} must be 1-128 characters: letters, digits, and . _ : @ -",
        )
    return raw


CurrentUser = Depends(current_user)
