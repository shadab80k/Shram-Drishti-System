"""Unit tests for the in-process rate limiter (audit S-5).

Covers the fixed-window 429 behaviour and the bucket-expiry sweep that
keeps the token->hits map bounded under distinct-token (incl. anonymous)
traffic.
"""

from __future__ import annotations

import time

from starlette.requests import Request
from starlette.responses import Response

from app.core import rate_limit
from app.core.rate_limit import RateLimitMiddleware

_LIMIT = 3


class _Settings:
    rate_limit_per_minute = _LIMIT


def _make_request(token: str | None = "tok") -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if token is not None:
        headers.append((b"authorization", token.encode()))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/v1/health",
        "raw_path": b"/api/v1/health",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    return Request(scope)


async def _ok(_: Request) -> Response:
    return Response("ok")


def _middleware() -> RateLimitMiddleware:
    return RateLimitMiddleware(app=_ok)  # type: ignore[arg-type]


def test_requests_under_limit_pass(monkeypatch):
    monkeypatch.setattr(rate_limit, "get_settings", lambda: _Settings())
    mw = _middleware()

    for _ in range(_LIMIT):
        resp = __import__("asyncio").run(mw.dispatch(_make_request(), _ok))
        assert resp.status_code == 200


def test_limit_exceeded_returns_429(monkeypatch):
    monkeypatch.setattr(rate_limit, "get_settings", lambda: _Settings())
    mw = _middleware()

    results = [
        __import__("asyncio").run(mw.dispatch(_make_request(), _ok))
        for _ in range(_LIMIT + 2)
    ]
    assert all(r.status_code == 200 for r in results[:_LIMIT])
    limited = results[_LIMIT:]
    assert all(r.status_code == 429 for r in limited)
    body = __import__("json").loads(limited[0].body)
    assert body["error"]["code"] == "rate_limited"


def test_expired_hits_do_not_count_toward_limit(monkeypatch):
    monkeypatch.setattr(rate_limit, "get_settings", lambda: _Settings())
    mw = _middleware()
    # stale hits from >60s ago must not count against the current window
    mw._hits["tok"] = [time.time() - 120.0] * 10

    resp = __import__("asyncio").run(mw.dispatch(_make_request(), _ok))
    assert resp.status_code == 200
    # and the stale timestamps are dropped from the bucket
    assert all(t > time.time() - 61.0 for t in mw._hits["tok"])


def test_distinct_tokens_do_not_share_a_limit(monkeypatch):
    monkeypatch.setattr(rate_limit, "get_settings", lambda: _Settings())
    mw = _middleware()

    for i in range(_LIMIT + 2):
        resp = __import__("asyncio").run(mw.dispatch(_make_request(f"tok-{i}"), _ok))
        assert resp.status_code == 200


def test_sweep_bounds_bucket_map(monkeypatch):
    """S-5 core: expired buckets are dropped once the map outgrows the cap."""
    monkeypatch.setattr(rate_limit, "get_settings", lambda: _Settings())
    mw = _middleware()
    # fill the map past the cap with fully-expired buckets
    for i in range(rate_limit._MAX_BUCKETS + 10):
        mw._hits[f"stale-{i}"] = [time.time() - 120.0]
    assert len(mw._hits) > rate_limit._MAX_BUCKETS

    # one more request triggers the opportunistic sweep
    __import__("asyncio").run(mw.dispatch(_make_request("fresh"), _ok))

    assert len(mw._hits) <= rate_limit._MAX_BUCKETS
    # only the live bucket survives
    assert set(mw._hits) == {"fresh"}
    assert mw._hits["fresh"]


def test_sweep_keeps_live_buckets(monkeypatch):
    monkeypatch.setattr(rate_limit, "get_settings", lambda: _Settings())
    mw = _middleware()
    mw._hits["live"] = [time.time() - 5.0]
    for i in range(rate_limit._MAX_BUCKETS + 10):
        mw._hits[f"stale-{i}"] = [time.time() - 120.0]

    __import__("asyncio").run(mw.dispatch(_make_request("fresh"), _ok))

    assert "live" in mw._hits
    assert "fresh" in mw._hits
    assert all("stale-" not in k for k in mw._hits)


def test_limit_zero_disables_rate_limiting(monkeypatch):
    class _Off:
        rate_limit_per_minute = 0

    monkeypatch.setattr(rate_limit, "get_settings", lambda: _Off())
    mw = _middleware()

    for _ in range(_LIMIT + 5):
        resp = __import__("asyncio").run(mw.dispatch(_make_request(), _ok))
        assert resp.status_code == 200
    assert mw._hits == {}
