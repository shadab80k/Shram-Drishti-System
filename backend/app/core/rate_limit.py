"""HTTP request rate limiting middleware (in-process, per token).

Deliberately dependency-free: a fixed window counter per API token with a
generous default. Production would front this with an API gateway; this keeps
the demo honest without Redis.
"""

import time
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings
from app.core.errors import error_payload

_EXEMPT_PATHS = {"/docs", "/openapi.json", "/redoc"}

# sweep threshold for the token->hits dict; above this, expired buckets are
# dropped so anonymous/distinct-token traffic cannot grow memory unboundedly
_MAX_BUCKETS = 10_000


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):  # noqa: ANN001, ANN204
        super().__init__(app)
        self.limit = get_settings().rate_limit_per_minute
        self._hits: dict[str, list[float]] = {}

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path in _EXEMPT_PATHS or self.limit <= 0:
            return await call_next(request)

        now = time.time()
        window_start = now - 60.0
        token = request.headers.get("Authorization", "anonymous")
        hits = self._hits.get(token, [])
        recent = [t for t in hits if t > window_start]
        recent.append(now)
        self._hits[token] = recent

        # opportunistic sweep: once the token map outgrows the cap, drop
        # buckets whose window has fully expired so stale tokens (and
        # anonymous churn) cannot accumulate forever (audit S-5)
        if len(self._hits) > _MAX_BUCKETS:
            swept: dict[str, list[float]] = {}
            for key, bucket in self._hits.items():
                live = [t for t in bucket if t > window_start]
                if live:
                    swept[key] = live
            self._hits = swept

        if len(recent) > self.limit:
            return JSONResponse(
                status_code=429,
                content=error_payload(
                    "rate_limited",
                    f"Rate limit exceeded ({self.limit} requests/minute).",
                ),
            )
        return await call_next(request)
