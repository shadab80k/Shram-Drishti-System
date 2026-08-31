"""Audit service: hash-chained, tamper-evident event log.

Every sensitive action appends an AuditLog row whose hash covers the
previous entry's hash (blockchain-style chain, no external deps). Any silent
edit to a row breaks every subsequent hash -> detectable via verify_chain().
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import AuditLog

logger = get_logger("app.audit")


def _last_entry(db: Session) -> AuditLog | None:
    """The chain tail: highest sequence number (uuid ids are not ordered and
    timestamps can tie, so the chain position is an explicit counter)."""
    return (
        db.execute(select(AuditLog).order_by(AuditLog.seq.desc(), AuditLog.id.desc()))
        .scalars()
        .first()
    )


def record_event(
    db: Session,
    actor: str,
    actor_role: str,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    status: str = "success",
    request_id: str = "-",
    metadata: dict | None = None,
) -> AuditLog:
    """Append a hash-chained audit event (call sites commit)."""
    last = _last_entry(db)
    prev_hash = last.hash if last else "GENESIS"
    next_seq = (last.seq + 1) if last else 1

    entry = AuditLog(
        seq=next_seq,
        actor=actor,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        request_id=request_id,
        metadata_json=metadata or {},
        prev_hash=prev_hash,
    )
    db.add(entry)
    # created_at is set by the column default on flush; materialize then hash
    db.flush()
    entry.hash = AuditLog.compute_hash(
        prev_hash,
        entry.seq,
        entry.actor,
        entry.action,
        entry.resource_type,
        entry.resource_id,
        entry.status,
        entry.request_id,
        str(entry.metadata_json),
    )
    db.flush()
    return entry


def verify_chain(db: Session) -> dict:
    """Verify the full audit chain; returns integrity report."""
    entries = list(
        db.execute(select(AuditLog).order_by(AuditLog.seq, AuditLog.id)).scalars().all()
    )
    prev = "GENESIS"
    broken_at: list[str] = []
    for entry in entries:
        expected = AuditLog.compute_hash(
            prev,
            entry.seq,
            entry.actor,
            entry.action,
            entry.resource_type,
            entry.resource_id,
            entry.status,
            entry.request_id,
            str(entry.metadata_json),
        )
        if entry.hash != expected or entry.prev_hash != prev:
            broken_at.append(entry.id)
        prev = entry.hash
    return {
        "entries": len(entries),
        "intact": len(broken_at) == 0,
        "broken_at": broken_at[:10],
        "note": "Hash chain verifies no silent edits to audit history."
        if not broken_at
        else f"Chain broken at {len(broken_at)} entries.",
    }
