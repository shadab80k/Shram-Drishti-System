"""Findings API: list/detail with filters + human decision endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.logging import get_logger, get_request_id
from app.core.masking import mask_text
from app.db.session import get_db
from app.models import (
    ComplianceRequirement,
    Document,
    Establishment,
    Finding,
    InspectorFeedback,
    LabourCodeSource,
)
from app.security import User, require_permission
from app.services.feedback.service import add_note, update_finding_status

router = APIRouter(prefix="/findings", tags=["findings"])
logger = get_logger("app.api.findings")


class StatusUpdate(BaseModel):
    status: str = Field(description="new | under_review | verified | dismissed | resolved")
    note: str = ""
    is_accurate: bool | None = None


class NoteCreate(BaseModel):
    note: str = Field(min_length=1)


@router.get("")
def list_findings(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("findings.read")),
    establishment_id: str | None = Query(None),
    finding_type: str | None = Query(None),
    severity: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(200, le=1000),
) -> dict:
    stmt = select(Finding).order_by(Finding.created_at.desc()).limit(limit)
    filters = []
    if establishment_id:
        filters.append(Finding.establishment_id == establishment_id)
    if finding_type:
        filters.append(Finding.finding_type == finding_type)
    if severity:
        filters.append(Finding.severity == severity)
    if status:
        filters.append(Finding.status == status)
    if filters:
        stmt = select(Finding).where(*filters).order_by(Finding.created_at.desc()).limit(limit)
    findings = list(db.execute(stmt).scalars().all())

    est_codes = {
        e.id: e.code
        for e in db.execute(select(Establishment).where(
            Establishment.id.in_({f.establishment_id for f in findings})
        )).scalars().all()
    } if findings else {}

    return {
        "items": [
            {
                "id": f.id,
                "finding_code": f.finding_code,
                "establishment_id": f.establishment_id,
                "establishment_code": est_codes.get(f.establishment_id, "?"),
                "finding_type": f.finding_type,
                "title": f.title,
                "severity": f.severity,
                "status": f.status,
                "confidence": f.confidence,
                "risk_contribution": f.risk_contribution,
                "period": f.detail_json.get("period", ""),
                "entity": f.detail_json.get("entity", ""),
                "kb_verified": bool(f.detail_json.get("kb_verified")),
                "created_at": f.created_at.isoformat(),
            }
            for f in findings
        ],
        "count": len(findings),
    }


@router.get("/{finding_id}")
def get_finding(
    finding_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("findings.read")),
) -> dict:
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding", finding_id)
    est = db.get(Establishment, finding.establishment_id)

    evidence_items = []
    for link in finding.evidence_links:
        ev = link.evidence
        if ev is None:
            continue
        doc = db.get(Document, ev.document_id)
        evidence_items.append(
            {
                "evidence_id": ev.id,
                "reason": link.reason,
                "document_id": ev.document_id,
                "document_title": doc.title if doc else "",
                "doc_type": doc.doc_type if doc else "",
                "page_number": ev.page_number,
                "bbox": ev.bbox_json,
                "extracted_text": mask_text(ev.extracted_text),
                "confidence": ev.confidence,
                "document_sha256": ev.document_sha256,
                "image_key": doc.storage_key if doc else "",
            }
        )

    requirement_block = None
    if finding.requirement_id:
        req = db.get(ComplianceRequirement, finding.requirement_id)
        if req is not None:
            src = db.get(LabourCodeSource, req.source_id)
            requirement_block = {
                "requirement_code": req.requirement_code,
                "title": req.title,
                "description": req.description,
                "evidence_expectation": req.evidence_expectation,
                "severity_hint": req.severity_hint,
                "citation": src.citation if src else "",
                "disclaimer": src.disclaimer if src else "",
                "kb_verified": True,
            }
    else:
        requirement_block = {
            "requirement_code": None,
            "kb_verified": False,
            "note": "No verified source found.",
        }

    feedback = list(
        db.execute(
            select(InspectorFeedback).where(InspectorFeedback.finding_id == finding.id)
            .order_by(InspectorFeedback.created_at)
        ).scalars().all()
    )

    return {
        "id": finding.id,
        "finding_code": finding.finding_code,
        "establishment": {
            "id": est.id,
            "code": est.code,
            "name": est.name,
        } if est else None,
        "finding_type": finding.finding_type,
        "title": finding.title,
        "description": finding.description,
        "severity": finding.severity,
        "status": finding.status,
        "confidence": finding.confidence,
        "risk_contribution": finding.risk_contribution,
        "detector": finding.detector,
        "rule_code": finding.rule_code,
        "rule_version": finding.rule_version,
        "detail": finding.detail_json,
        "recommended_verification": finding.recommended_verification,
        "suggested_action": finding.suggested_action,
        "evidence": evidence_items,
        "requirement": requirement_block,
        "human_review": [
            {
                "reviewer": fb.reviewer,
                "decision": fb.decision,
                "note": fb.note,
                "is_accurate": fb.is_accurate,
                "at": fb.created_at.isoformat(),
            }
            for fb in feedback
        ],
        "system_interpretation": "Potential compliance gap requiring verification - not a legal conclusion.",
        "ai_boundary": "This finding is AI decision-support. Final decision rests with the inspector.",
    }


@router.patch("/{finding_id}/status")
def patch_finding_status(
    finding_id: str,
    update: StatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("findings.update_status")),
) -> dict:
    finding = update_finding_status(
        db,
        finding_id=finding_id,
        new_status=update.status,
        reviewer=user.username,
        role=user.role.value,
        note=update.note,
        is_accurate=update.is_accurate,
        request_id=get_request_id(),
    )
    return {"id": finding.id, "status": finding.status, "reviewer": user.username}


@router.post("/{finding_id}/notes")
def post_finding_note(
    finding_id: str,
    body: NoteCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("findings.add_note")),
) -> dict:
    feedback = add_note(
        db,
        finding_id=finding_id,
        reviewer=user.username,
        role=user.role.value,
        note=body.note,
        request_id=get_request_id(),
    )
    return {"id": feedback.id, "ok": True}
