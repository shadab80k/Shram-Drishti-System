"""Compliance rule engine: signals -> requirement-mapped findings.

Deterministic mapping: every anomaly signal is linked to an approved KB
requirement (by requirement_code or rule_code). If no approved requirement
matches, the finding is still persisted but cites
"No verified source found." - never a fabricated clause.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    ComplianceRequirement,
    ComplianceRule,
    Document,
    Establishment,
    Evidence,
    Finding,
    FindingEvidence,
)
from app.services.anomaly.detectors import AnomalySignal

logger = get_logger("app.rules")

UNVERIFIED = "No verified source found."


def requirement_map(db: Session) -> dict[str, str]:
    """rule_code -> requirement_id (approved requirements only)."""
    rules = db.execute(
        select(ComplianceRule.rule_code, ComplianceRule.requirement_id).join(
            ComplianceRequirement,
            ComplianceRequirement.id == ComplianceRule.requirement_id,
        ).where(ComplianceRequirement.approval_status == "approved")
    ).all()
    return {rule_code: req_id for rule_code, req_id in rules}


def _resolve_requirement(db: Session, sig: AnomalySignal, req_map: dict) -> str | None:
    if sig.requirement_code:
        row = db.execute(
            select(ComplianceRequirement.id).where(
                ComplianceRequirement.requirement_code == sig.requirement_code,
                ComplianceRequirement.approval_status == "approved",
            )
        ).scalar_one_or_none()
        if row:
            return row
    if sig.rule_code and sig.rule_code in req_map:
        return req_map[sig.rule_code]
    return None


def _link_evidence(db: Session, est: Establishment, sig: AnomalySignal, finding: Finding) -> None:
    """Attach concrete evidence rows for the signal, capped at 3 links."""
    doc_ids = list(
        db.execute(
            select(Document.id).where(Document.establishment_id == est.id)
        ).scalars().all()
    )
    if not doc_ids:
        return

    linked: set[str] = set()

    # 1) explicit evidence refs emitted by the detector
    for doc_id, cell_label in sig.evidence_refs:
        if not doc_id:
            continue
        rows = db.execute(
            select(Evidence)
            .where(Evidence.document_id == doc_id)
            .limit(50)
        ).scalars().all()
        needle = cell_label.split("=", 1)[-1].strip()[:24] if "=" in cell_label else cell_label[:40]
        matched = [
            ev for ev in rows
            if needle in (ev.extracted_text or "") or needle in (ev.label or "")
        ][:3]
        if not matched:
            matched = list(rows[:1])
        for ev in matched:
            if ev.id in linked:
                continue
            linked.add(ev.id)
            db.add(FindingEvidence(finding_id=finding.id, evidence_id=ev.id, reason=cell_label[:250]))

    # 2) entity-based fallback: evidence lines mentioning the employee/entity
    if sig.entity and sig.entity not in ("ALL", "licence") and len(linked) < 3:
        rows = db.execute(
            select(Evidence)
            .where(Evidence.document_id.in_(doc_ids))
            .where(Evidence.extracted_text.like(f"%{sig.entity}%"))
            .limit(3 - len(linked))
        ).scalars().all()
        for ev in rows:
            if ev.id in linked:
                continue
            linked.add(ev.id)
            db.add(
                FindingEvidence(
                    finding_id=finding.id,
                    evidence_id=ev.id,
                    reason=f"Record row for {sig.entity}"[:250],
                )
            )


def persist_signals(
    db: Session,
    est: Establishment,
    signals: list[AnomalySignal],
    req_map: dict[str, str],
) -> list[Finding]:
    """Persist detector signals as requirement-mapped findings with evidence."""
    findings: list[Finding] = []
    for sig in signals:
        requirement_id = _resolve_requirement(db, sig, req_map)
        finding = Finding(
            establishment_id=est.id,
            finding_code=sig.finding_code,
            finding_type=sig.finding_type,
            title=sig.title,
            description=sig.description,
            status="new",
            severity=sig.severity,
            confidence=sig.confidence,
            detector=sig.finding_type,
            rule_code=sig.rule_code,
            requirement_id=requirement_id,
            recommended_verification=sig.recommended_verification,
            suggested_action=sig.recommended_verification,
            rule_version="rules-v1",
            detail_json={
                **sig.detail,
                "kb_verified": requirement_id is not None,
                "kb_note": "" if requirement_id is not None else UNVERIFIED,
                "entity": sig.entity,
                "period": sig.period,
                "finding_code": sig.finding_code,
            },
            source_ground_truth="system",
        )
        db.add(finding)
        db.flush()
        _link_evidence(db, est, sig, finding)
        findings.append(finding)

    db.flush()
    logger.info("rules.persisted", establishment=est.code, findings=len(findings))
    return findings
