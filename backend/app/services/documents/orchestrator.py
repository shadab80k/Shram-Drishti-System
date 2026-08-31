"""Analysis orchestrator: ties detectors -> findings -> risk -> DB.

Used by the bootstrap/seed flow and the admin re-run endpoint. Explicit,
step-logged, reproducible: detectors run per establishment over the
normalized facts, findings persist with evidence links, then the
deterministic risk engine scores and decomposes.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    Document,
    DocumentPage,
    Establishment,
    Finding,
    FindingEvidence,
    RiskFactor,
    RiskScore,
)
from app.services.anomaly import detectors as det
from app.services.anomaly.pattern_model import pattern_signals, run_pattern_anomaly
from app.services.compliance.engine import persist_signals, requirement_map
from app.services.documents import normalization
from app.services.risk.engine import RiskInputFinding, score_establishment_risk

logger = get_logger("app.orchestrator")


def _ocr_conf_mean(db: Session, est: Establishment) -> float | None:
    row = db.execute(
        select(func.avg(DocumentPage.ocr_confidence))
        .join(Document, Document.id == DocumentPage.document_id)
        .where(Document.establishment_id == est.id)
    ).scalar()
    return float(row) if row is not None else None


def analyze_establishment(
    db: Session,
    est: Establishment,
    pattern_result: tuple[float, bool, list[str], dict[str, float]] | None = None,
) -> dict:
    """Run detectors + risk scoring for one establishment; persist findings."""
    # refresh the cross-document fact view so detectors always see current data
    normalization.normalize_establishment(db, est.id)

    # fresh pass: previous auto findings/scores are replaced (idempotent re-run)
    db.query(FindingEvidence).where(
        FindingEvidence.finding_id.in_(
            select(Finding.id).where(Finding.establishment_id == est.id)
        )
    ).delete(synchronize_session=False)
    db.query(Finding).where(Finding.establishment_id == est.id).delete(
        synchronize_session=False
    )
    db.query(RiskScore).where(RiskScore.establishment_id == est.id).delete(
        synchronize_session=False
    )
    db.flush()

    signals = det.run_all_detectors(db, est)
    if pattern_result is not None:
        score, is_anomaly, top, _feats = pattern_result
        ocr_mean = _ocr_conf_mean(db, est)
        signals.extend(pattern_signals(est, score, is_anomaly, top, ocr_conf_mean=ocr_mean))

    req_map = requirement_map(db)
    findings = persist_signals(db, est, signals, req_map)

    pattern_score = pattern_result[0] if pattern_result else None
    result = score_establishment_risk(
        [
            RiskInputFinding(
                finding_id=f.id,
                finding_type=f.finding_type,
                severity=f.severity,
                confidence=f.confidence,
            )
            for f in findings
        ],
        ocr_conf_mean=_ocr_conf_mean(db, est),
        pattern_score=pattern_score,
    )

    risk = RiskScore(
        establishment_id=est.id,
        score=result.score,
        priority=result.priority,
        score_version=result.score_version,
        model_name=result.model_name,
        finding_count=len(findings),
        explanation=result.explanation,
        recommended_next_step=result.recommended_next_step,
        is_current=True,
    )
    db.add(risk)
    db.flush()
    for factor in result.factors:
        db.add(
            RiskFactor(
                risk_score_id=risk.id,
                factor_key=factor.factor_key,
                label=factor.label,
                points=round(factor.points, 2),
                weight=factor.weight,
                raw_value=round(factor.raw_value, 4),
                finding_ids_json=factor.finding_ids,
                evidence_ids_json=[],
            )
        )

    for f in findings:
        f.risk_contribution = round(result.score / max(len(findings), 1), 1)
    db.flush()

    return {
        "establishment": est.code,
        "findings": len(findings),
        "score": result.score,
        "priority": result.priority,
    }


def analyze_all(db: Session) -> dict:
    """Full analysis pass over every establishment (detectors + pattern + risk)."""
    establishments = list(
        db.execute(select(Establishment).order_by(Establishment.code)).scalars().all()
    )
    pattern_results = run_pattern_anomaly(db, establishments)

    summary = [analyze_establishment(db, est, pattern_results.get(est.id)) for est in establishments]
    db.commit()
    logger.info(
        "orchestrator.analyze_all",
        establishments=len(establishments),
        findings=sum(s["findings"] for s in summary),
    )
    return {
        "establishments": len(establishments),
        "total_findings": sum(s["findings"] for s in summary),
        "by_priority": {
            p: sum(1 for s in summary if s["priority"] == p)
            for p in ("LOW", "MEDIUM", "HIGH", "CRITICAL")
        },
    }
