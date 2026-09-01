"""Integration tests: API surface via TestClient (auth, RBAC, envelope)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

INSPECTOR = {"Authorization": "Bearer inspector-token-1"}
ADMIN = {"Authorization": "Bearer admin-token-1"}
AUDITOR = {"Authorization": "Bearer auditor-token-1"}


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def test_health_public(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["external_ai_enabled"] is False


def test_request_id_header(client):
    r = client.get("/api/v1/health")
    assert r.headers.get("X-Request-ID")


def test_401_without_token(client):
    r = client.get("/api/v1/findings")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"
    assert r.json()["error"]["request_id"]


def test_403_role_enforcement(client):
    r = client.get("/api/v1/audit", headers=INSPECTOR)
    assert r.status_code == 403
    r = client.get("/api/v1/audit", headers=AUDITOR)
    assert r.status_code == 200


def test_unknown_token_401(client):
    r = client.get("/api/v1/findings", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_kb_sources_require_auth(client):
    r = client.get("/api/v1/knowledge-base/sources")
    assert r.status_code == 401
    r = client.get("/api/v1/knowledge-base/sources", headers=INSPECTOR)
    assert r.status_code == 200


def test_error_envelope_format(client):
    r = client.get("/api/v1/establishments/does-not-exist", headers=INSPECTOR)
    assert r.status_code == 404
    body = r.json()
    assert body["error"]["code"] == "not_found"
    assert "not found" in body["error"]["message"]


def test_copilot_requires_permission(client):
    r = client.post(
        "/api/v1/copilot/ask",
        headers={"Authorization": "Bearer kbadmin-token-1"},
        json={"question": "why flagged?"},
    )
    assert r.status_code == 403


def test_admin_system_info(client):
    r = client.get("/api/v1/admin/system", headers=ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert body["providers"]["external_possible"] is False
    assert "demo_tokens" in client.get("/api/v1/admin/roles", headers=ADMIN).json()


def test_admin_requires_admin_role(client):
    r = client.get("/api/v1/admin/system", headers=INSPECTOR)
    assert r.status_code == 403


def test_metrics_shape(client):
    r = client.get("/api/v1/metrics", headers=INSPECTOR)
    assert r.status_code == 200
    assert "counts" in r.json()


class TestPriorityEndpointLimitContract:
    """Lock the GET /establishments/priority limit contract at le=100.

    The frontend Establishments page previously sent limit=500 and got a 422
    (see frontend/tests/establishments-page.test.tsx). These tests pin the
    backend side: raising the cap requires a conscious contract change here.
    """

    def test_limit_100_is_the_accepted_maximum(self, client):
        r = client.get("/api/v1/establishments/priority?limit=100", headers=INSPECTOR)
        assert r.status_code == 200
        assert isinstance(r.json()["items"], list)

    def test_limit_101_is_rejected_with_422(self, client):
        r = client.get("/api/v1/establishments/priority?limit=101", headers=INSPECTOR)
        assert r.status_code == 422

    def test_limit_500_is_rejected_with_422(self, client):
        r = client.get("/api/v1/establishments/priority?limit=500", headers=INSPECTOR)
        assert r.status_code == 422
