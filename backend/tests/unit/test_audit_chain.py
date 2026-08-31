"""Unit tests: audit hash chain tamper-evidence."""

from __future__ import annotations

from app.services.audit.service import record_event, verify_chain


def test_chain_verifies(db):
    record_event(db, actor="a", actor_role="inspector", action="view", resource_type="finding")
    record_event(db, actor="b", actor_role="inspector", action="note", resource_type="finding")
    db.commit()
    report = verify_chain(db)
    assert report["intact"] is True
    assert report["entries"] >= 2


def test_tamper_breaks_chain(db):
    record_event(db, actor="a", actor_role="inspector", action="one", resource_type="x")
    record_event(db, actor="b", actor_role="inspector", action="two", resource_type="x")
    db.commit()

    # silently modify an entry (simulating tampering)
    from app.models import AuditLog

    entry = db.query(AuditLog).order_by(AuditLog.created_at).first()
    entry.action = "tampered"
    db.commit()

    report = verify_chain(db)
    assert report["intact"] is False
    assert report["broken_at"]
