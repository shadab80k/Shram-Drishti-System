"""S-7: audit events generated through routers must carry the request's
request_id (from the X-Request-ID middleware context), never the '-'
placeholder."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import (
    AuditLog,
    ComplianceRequirement,
    Finding,
    LabourCodeSource,
)
from tests.unit.test_phase4_hardening import _make_establishment

ADMIN = {"Authorization": "Bearer admin-token-1"}
INSPECTOR = {"Authorization": "Bearer inspector-token-1"}
KB_ADMIN = {"Authorization": "Bearer kbadmin-token-1"}


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _finding(db: Session) -> Finding:
    marker = uuid4().hex[:8]
    est = _make_establishment(db, f"S7-EST-{marker}")
    finding = Finding(
        establishment_id=est.id,
        finding_code=f"FD-S7-{marker}",
        finding_type="missing_field",
        title="S-7 wiring fixture",
        description="test",
        severity="low",
        status="new",
        detector="test",
    )
    db.add(finding)
    db.commit()
    return finding


def _events_for(db: Session, action: str, resource_id: str) -> list[AuditLog]:
    return list(
        db.execute(
            select(AuditLog).where(AuditLog.action == action, AuditLog.resource_id == resource_id)
        ).scalars().all()
    )


class TestAuditRequestIdWiring:
    def test_finding_status_change_carries_request_id(self, db, client):
        finding = _finding(db)
        rid = "rid-s7-status-001"

        r = client.patch(
            f"/api/v1/findings/{finding.id}/status",
            json={"status": "under_review"},
            headers={**INSPECTOR, "X-Request-ID": rid},
        )
        assert r.status_code == 200

        db.expire_all()
        events = _events_for(db, "finding.status_change", finding.id)
        assert events, "status change must be audited"
        assert all(e.request_id == rid for e in events)

    def test_finding_note_carries_request_id(self, db, client):
        finding = _finding(db)
        rid = "rid-s7-note-002"

        r = client.post(
            f"/api/v1/findings/{finding.id}/notes",
            json={"note": "verified against register"},
            headers={**INSPECTOR, "X-Request-ID": rid},
        )
        assert r.status_code == 200

        db.expire_all()
        events = _events_for(db, "finding.note_added", finding.id)
        assert events
        assert all(e.request_id == rid for e in events)

    def test_admin_rerun_carries_request_id(self, db, client):
        rid = "rid-s7-rerun-003"

        r = client.post(
            "/api/v1/admin/rerun-analysis",
            headers={**ADMIN, "X-Request-ID": rid},
        )
        assert r.status_code == 200

        db.expire_all()
        events = _events_for(db, "admin.rerun_analysis", "")
        assert events
        assert all(e.request_id == rid for e in events)

    def test_kb_approval_carries_request_id(self, db, client):
        marker = uuid4().hex[:8]
        src = LabourCodeSource(
            code=f"LC-S7-{marker}",
            title="S-7 wiring fixture source",
            citation="synthetic test source",
            content="test",
        )
        db.add(src)
        db.flush()  # assign src.id before the FK references it
        req = ComplianceRequirement(
            source_id=src.id,
            requirement_code=f"REQ-S7-{marker}",
            title="S-7 wiring fixture",
            approval_status="pending",
        )
        db.add(req)
        db.commit()
        rid = "rid-s7-kb-004"
        try:
            r = client.post(
                f"/api/v1/knowledge-base/requirements/{req.id}/approve",
                headers={**KB_ADMIN, "X-Request-ID": rid},
            )
            assert r.status_code == 200, r.text

            db.expire_all()
            events = _events_for(db, "kb.requirement_approved", req.id)
            assert events
            assert all(e.request_id == rid for e in events)
        finally:
            # this row would otherwise pollute KB-grounding tests downstream
            db.delete(req)
            db.delete(src)
            db.commit()

    def test_generated_request_id_propagates_when_header_absent(self, db, client):
        """No X-Request-ID header -> middleware generates one; the audit
        event must carry that same generated id, not the '-' placeholder."""
        finding = _finding(db)

        r = client.post(
            f"/api/v1/findings/{finding.id}/notes",
            json={"note": "no header case"},
            headers=INSPECTOR,
        )
        assert r.status_code == 200
        generated = r.headers["X-Request-ID"]
        assert generated and generated != "-"

        db.expire_all()
        events = _events_for(db, "finding.note_added", finding.id)
        assert events
        assert all(e.request_id == generated for e in events)
