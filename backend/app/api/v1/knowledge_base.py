"""Knowledge base API: browse approved sources/requirements/rules + approve."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.logging import get_logger, get_request_id
from app.db.session import get_db
from app.models import (
    ComplianceRequirement,
    ComplianceRule,
    KnowledgeBaseVersion,
    LabourCodeSource,
)
from app.security import User, require_permission
from app.services.audit.service import record_event
from app.services.knowledge_base.service import (
    approve_requirement,
    search_requirements,
)

router = APIRouter(prefix="/knowledge-base", tags=["knowledge-base"])
logger = get_logger("app.api.kb")


@router.get("/sources")
def list_sources(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("kb.read")),
) -> dict:
    sources = list(db.execute(select(LabourCodeSource)).scalars().all())
    return {
        "items": [
            {
                "id": s.id,
                "code": s.code,
                "title": s.title,
                "citation": s.citation,
                "disclaimer": s.disclaimer,
                "approval_status": s.approval_status,
                "version": s.version,
            }
            for s in sources
        ],
        "count": len(sources),
        "disclaimer": (
            "All KB content in this prototype is synthetic demo content, clearly "
            "labelled; it is not statute text and must not be treated as legal advice."
        ),
    }


@router.get("/requirements")
def list_requirements(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("kb.read")),
    source_code: str | None = Query(None),
) -> dict:
    stmt = select(ComplianceRequirement, LabourCodeSource).join(
        LabourCodeSource, LabourCodeSource.id == ComplianceRequirement.source_id
    )
    if source_code:
        stmt = stmt.where(LabourCodeSource.code == source_code)
    rows = db.execute(stmt).all()

    items = []
    for req, src in rows:
        rules = list(
            db.execute(
                select(ComplianceRule).where(ComplianceRule.requirement_id == req.id)
            ).scalars().all()
        )
        items.append(
            {
                "id": req.id,
                "requirement_code": req.requirement_code,
                "title": req.title,
                "description": req.description,
                "applies_to_doc_types": req.applies_to_doc_types,
                "expected_fields": req.expected_fields,
                "evidence_expectation": req.evidence_expectation,
                "severity_hint": req.severity_hint,
                "approval_status": req.approval_status,
                "source": {"code": src.code, "title": src.title, "citation": src.citation},
                "rules": [
                    {
                        "rule_code": r.rule_code,
                        "rule_type": r.rule_type,
                        "description": r.description,
                        "config": r.config_json,
                        "severity": r.severity,
                        "version": r.version,
                    }
                    for r in rules
                ],
            }
        )
    return {"items": items, "count": len(items)}


@router.get("/search")
def search_kb(
    q: str = Query(..., min_length=3),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("kb.read")),
) -> dict:
    results = search_requirements(db, q)
    return {
        "query": q,
        "results": results,
        "count": len(results),
        "fallback_message": "No verified source found." if not results else None,
    }


@router.get("/versions")
def kb_versions(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("kb.read")),
) -> dict:
    rows = list(
        db.execute(
            select(KnowledgeBaseVersion).order_by(KnowledgeBaseVersion.created_at.desc())
        ).scalars().all()
    )
    return {
        "items": [
            {
                "kb_version": v.kb_version,
                "notes": v.notes,
                "source_count": v.source_count,
                "requirement_count": v.requirement_count,
                "rule_count": v.rule_count,
                "published_by": v.published_by,
                "published_at": v.created_at.isoformat(),
            }
            for v in rows
        ]
    }


@router.post("/requirements/{requirement_id}/approve")
def approve_kb_requirement(
    requirement_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("kb.approve")),
) -> dict:
    req = approve_requirement(db, requirement_id, approver=user.username)
    if req is None:
        raise NotFoundError("Requirement", requirement_id)
    record_event(
        db,
        actor=user.username,
        actor_role=user.role.value,
        action="kb.requirement_approved",
        resource_type="requirement",
        resource_id=requirement_id,
        request_id=get_request_id(),
        metadata={"requirement_code": req.requirement_code},
    )
    db.commit()
    return {"id": req.id, "requirement_code": req.requirement_code, "status": "approved"}
