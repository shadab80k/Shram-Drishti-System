"""Integration tests: security response headers (audit S-3)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

TOKEN = {"Authorization": "Bearer inspector-token-1"}


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def test_headers_on_public_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert r.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"


def test_headers_on_error_envelope(client):
    # 404 error envelope must still be hardened
    r = client.get("/api/v1/establishments/00000000-0000-0000-0000-000000000000", headers=TOKEN)
    assert r.status_code == 404
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"


def test_headers_on_storage_object_response(client):
    # the raw-object endpoint (served bytes) must be nosniff-protected
    r = client.get("/api/v1/storage/..%2fetc%2fpasswd", headers=TOKEN)
    assert r.status_code == 404
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_hsts_absent_in_dev(client):
    r = client.get("/api/v1/health")
    assert "Strict-Transport-Security" not in r.headers, (
        "HSTS is production-only (meaningful behind TLS); dev must not set it"
    )
