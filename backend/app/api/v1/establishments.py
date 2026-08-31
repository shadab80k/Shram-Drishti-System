"""Establishments API: list, detail, risk, findings, cross-doc checks."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models import (
    Document,
    Establishment,
    Finding,
    NormalizedFact,
    RiskFactor,
    RiskScore,
)
from app.security import User, require_permission

router = APIRouter(prefix="/establishments", tags=["establishments"])


def _get_establishment(db: Session, establishment_id: str) -> Establishment:
    est = db.get(Establishment, establishment_id)
    if est is None:
        raise NotFoundError("Establishment", establishment_id)
    return est


def _risk_payload(db: Session, est: Establishment) -> dict | None:
    risk = db.execute(
        select(RiskScore)
        .where(RiskScore.establishment_id == est.id, RiskScore.is_current.is_(True))
        .order_by(RiskScore.created_at.desc())
    ).scalars().first()
    if risk is None:
        return None
    factors = list(
        db.execute(select(RiskFactor).where(RiskFactor.risk_score_id == risk.id)).scalars().all()
    )
    factors.sort(key=lambda f: -f.points)
    return {
        "score": risk.score,
        "priority": risk.priority,
        "score_version": risk.score_version,
        "model_name": risk.model_name,
        "explanation": risk.explanation,
        "recommended_next_step": risk.recommended_next_step,
        "factors": [
            {
                "factor_key": f.factor_key,
                "label": f.label,
                "points": f.points,
                "weight": f.weight,
                "raw_value": f.raw_value,
                "finding_ids": f.finding_ids_json,
            }
            for f in factors
        ],
    }


@router.get("")
def list_establishments(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("establishments.read")),
    priority: str | None = Query(None),
    limit: int = Query(100, le=500),
) -> dict:
    stmt = select(Establishment).order_by(Establishment.code).limit(limit)
    if priority:
        stmt = (
            select(Establishment)
            .join(RiskScore, RiskScore.establishment_id == Establishment.id)
            .where(RiskScore.is_current.is_(True), RiskScore.priority == priority.upper())
            .order_by(Establishment.code)
            .limit(limit)
        )
    establishments = list(db.execute(stmt).scalars().all())
    if not establishments:
        return {"items": [], "count": 0}

    # bulk-load current scores + finding counts in two queries (no N+1)
    est_ids = [est.id for est in establishments]
    scores = {
        rs.establishment_id: rs
        for rs in db.execute(
            select(RiskScore).where(
                RiskScore.establishment_id.in_(est_ids),
                RiskScore.is_current.is_(True),
            )
        ).scalars().all()
    }
    from sqlalchemy import func  # noqa: PLC0415

    finding_counts: dict[str, int] = {
        row[0]: int(row[1])
        for row in db.execute(
            select(Finding.establishment_id, func.count())
            .where(Finding.establishment_id.in_(est_ids))
            .group_by(Finding.establishment_id)
        ).all()
    }

    items = [
        {
            "id": est.id,
            "code": est.code,
            "name": est.name,
            "sector": est.sector,
            "district": est.district,
            "state": est.state,
            "employee_count_declared": est.employee_count_declared,
            "risk": scores[est.id].score if est.id in scores else None,
            "priority": scores[est.id].priority if est.id in scores else "NOT_SCORED",
            "finding_count": finding_counts.get(est.id, 0),
        }
        for est in establishments
    ]
    return {"items": items, "count": len(items)}


@router.get("/priority")
def establishments_by_priority(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("establishments.read")),
    limit: int = Query(20, le=100),
) -> dict:
    """The inspector's main view: establishments ordered by risk score desc."""
    rows = db.execute(
        select(Establishment, RiskScore)
        .join(RiskScore, RiskScore.establishment_id == Establishment.id)
        .where(RiskScore.is_current.is_(True))
        .order_by(RiskScore.score.desc())
        .limit(limit)
    ).all()
    if not rows:
        return {"items": [], "count": 0}

    from sqlalchemy import func  # noqa: PLC0415

    finding_counts: dict[str, int] = {
        row[0]: int(row[1])
        for row in db.execute(
            select(Finding.establishment_id, func.count())
            .where(Finding.establishment_id.in_([est.id for est, _ in rows]))
            .group_by(Finding.establishment_id)
        ).all()
    }
    items = [
        {
            "id": est.id,
            "code": est.code,
            "name": est.name,
            "district": est.district,
            "score": risk.score,
            "priority": risk.priority,
            "finding_count": finding_counts.get(est.id, 0),
            "why": risk.explanation,
        }
        for est, risk in rows
    ]
    return {"items": items, "count": len(items)}


@router.get("/{establishment_id}")
def get_establishment(
    establishment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("establishments.read")),
) -> dict:
    est = _get_establishment(db, establishment_id)
    documents = list(
        db.execute(select(Document).where(Document.establishment_id == est.id)).scalars().all()
    )
    findings = list(
        db.execute(
            select(Finding).where(Finding.establishment_id == est.id)
            .order_by(Finding.severity.desc())
        ).scalars().all()
    )
    return {
        "id": est.id,
        "code": est.code,
        "name": est.name,
        "sector": est.sector,
        "district": est.district,
        "state": est.state,
        "registration_number": est.registration_number,
        "employee_count_declared": est.employee_count_declared,
        "risk": _risk_payload(db, est),
        "documents": [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "title": d.title,
                "period": d.period,
                "status": d.status,
                "sha256": d.sha256[:16],
            }
            for d in documents
        ],
        "findings": [
            {
                "id": f.id,
                "finding_code": f.finding_code,
                "finding_type": f.finding_type,
                "title": f.title,
                "severity": f.severity,
                "status": f.status,
                "confidence": f.confidence,
                "kb_verified": bool(f.detail_json.get("kb_verified")),
            }
            for f in findings
        ],
        "disclaimer": "AI decision-support output - requires inspector verification.",
    }


@router.get("/{establishment_id}/cross-doc")
def cross_doc_view(
    establishment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("establishments.read")),
) -> dict:
    """The normalized cross-document fact view for this establishment."""
    est = _get_establishment(db, establishment_id)
    facts = list(
        db.execute(
            select(NormalizedFact)
            .where(NormalizedFact.establishment_id == est.id)
            .order_by(NormalizedFact.metric)
        ).scalars().all()
    )
    grouped: dict[str, list[dict]] = {}
    for fact in facts:
        grouped.setdefault(fact.period, []).append(
            {
                "metric": fact.metric,
                "value": fact.value,
                "row_count": fact.row_count,
                "source_documents": len(fact.source_doc_ids_json),
            }
        )
    return {
        "establishment": {"id": est.id, "code": est.code, "name": est.name},
        "periods": grouped,
        "note": "Normalized facts across wage, attendance and EPF records.",
    }
