"""Audit API: hash-chained event trail + integrity verification."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import AuditLog
from app.security import User, require_permission
from app.services.audit.service import verify_chain

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def list_events(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("audit.read")),
    resource_type: str | None = Query(None),
    limit: int = Query(200, le=1000),
) -> dict:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    if resource_type:
        stmt = select(AuditLog).where(AuditLog.resource_type == resource_type).order_by(
            AuditLog.created_at.desc()
        ).limit(limit)
    events = list(db.execute(stmt).scalars().all())
    return {
        "items": [
            {
                "id": e.id,
                "actor": e.actor,
                "actor_role": e.actor_role,
                "action": e.action,
                "resource_type": e.resource_type,
                "resource_id": e.resource_id,
                "status": e.status,
                "request_id": e.request_id,
                "metadata": e.metadata_json,
                "prev_hash": e.prev_hash[:12],
                "hash": e.hash[:12],
                "at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "count": len(events),
    }


@router.get("/verify")
def verify(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("audit.read")),
) -> dict:
    return verify_chain(db)
