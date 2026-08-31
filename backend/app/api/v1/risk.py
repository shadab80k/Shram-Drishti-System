"""Risk API: scores, factor decomposition, model cards (benchmark)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models import Establishment, ExperimentLog, ModelCard, RiskScore
from app.security import User, require_permission

router = APIRouter(prefix="/risk", tags=["risk"])


@router.get("/model-cards")
def model_cards(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("risk.read")),
) -> dict:
    cards = list(db.execute(select(ModelCard)).scalars().all())
    return {
        "items": [
            {
                "model_name": c.model_name,
                "model_type": c.model_type,
                "model_version": c.model_version,
                "purpose": c.purpose,
                "training_data": c.training_data_desc,
                "hyperparams": c.hyperparams_json,
                "metrics": c.metrics_json,
                "limitations": c.limitations_json,
                "ethics_note": c.ethics_note,
                "trained_at": c.trained_at.isoformat() if c.trained_at else None,
                "artifact_path": c.artifact_path,
            }
            for c in cards
        ],
        "note": "Official scoring is the deterministic risk-v1 engine; ML cards are benchmarks.",
    }


@router.get("/experiments")
def experiments(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("risk.read")),
    limit: int = 50,
) -> dict:
    rows = list(
        db.execute(
            select(ExperimentLog).order_by(ExperimentLog.created_at.desc()).limit(limit)
        ).scalars().all()
    )
    return {
        "items": [
            {
                "experiment": e.experiment_name,
                "run_type": e.run_type,
                "params": e.params_json,
                "metrics": e.metrics_json,
                "dataset": e.dataset_desc,
                "notes": e.notes,
                "at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }


@router.get("/establishment/{establishment_id}")
def establishment_risk(
    establishment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("risk.read")),
) -> dict:
    est = db.get(Establishment, establishment_id)
    if est is None:
        raise NotFoundError("Establishment", establishment_id)
    scores = list(
        db.execute(
            select(RiskScore)
            .options(selectinload(RiskScore.factors))
            .where(RiskScore.establishment_id == est.id)
            .order_by(RiskScore.created_at.desc())
        ).scalars().all()
    )
    if not scores:
        raise HTTPException(404, f"No risk score computed yet for {est.code}")
    current = scores[0]
    factors = sorted(current.factors, key=lambda f: -f.points)
    return {
        "establishment": {"id": est.id, "code": est.code, "name": est.name},
        "current": {
            "score": current.score,
            "priority": current.priority,
            "score_version": current.score_version,
            "model_name": current.model_name,
            "finding_count": current.finding_count,
            "explanation": current.explanation,
            "recommended_next_step": current.recommended_next_step,
            "computed_at": current.created_at.isoformat(),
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
        },
        "history": [
            {
                "score": s.score,
                "priority": s.priority,
                "score_version": s.score_version,
                "at": s.created_at.isoformat(),
            }
            for s in scores
        ],
        "semantics": "Inspection-priority score. NOT a probability of guilt and NOT a legal conclusion.",
    }
