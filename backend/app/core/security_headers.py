"""Security response headers middleware (audit S-3).

Applies baseline browser-hardening headers to every response, including
error envelopes:

- X-Content-Type-Options: nosniff  (no MIME sniffing on /storage objects)
- X-Frame-Options: DENY             (no clickjacking embedding)
- Referrer-Policy: no-referrer     (no cross-origin leakage via referrer)
- Content-Security-Policy: default-src 'none'; frame-ancestors 'none'
- Strict-Transport-Security        (production only - meaningful behind TLS)

The dashboard is a separate origin (CORS-governed); these headers protect
directly-served API/object responses.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import get_settings

_CSP = "default-src 'none'; frame-ancestors 'none'"
_HSTS = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = _CSP
        if get_settings().app_env == "production":
            response.headers["Strict-Transport-Security"] = _HSTS
        return response
