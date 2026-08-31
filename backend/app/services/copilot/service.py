"""Inspector Copilot: retrieval-grounded, deterministic Q&A. No hallucination.

Answers are assembled from DB facts (findings, evidence, risk factors, KB).
If grounding is insufficient, the copilot answers exactly:
"Insufficient verified evidence." - it never invents law or data.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    ComplianceRequirement,
    Establishment,
    Finding,
    RiskFactor,
    RiskScore,
)
from app.services.knowledge_base.service import FALLBACK_MESSAGE, search_requirements

logger = get_logger("app.copilot")

INSUFFICIENT = "Insufficient verified evidence."


def _current_risk(db: Session, establishment_id: str) -> RiskScore | None:
    return db.execute(
        select(RiskScore)
        .where(
            RiskScore.establishment_id == establishment_id,
            RiskScore.is_current.is_(True),
        )
        .order_by(RiskScore.created_at.desc())
    ).scalars().first()


def _findings(db: Session, establishment_id: str) -> list[Finding]:
    return list(
        db.execute(
            select(Finding).where(Finding.establishment_id == establishment_id)
            .order_by(Finding.severity.desc())
        ).scalars().all()
    )


def answer_question(
    db: Session,
    question: str,
    establishment_id: str | None = None,
    finding_id: str | None = None,
) -> dict:
    """Route a natural-language question to a deterministic grounded handler."""
    q = question.lower()

    if finding_id:
        return _answer_about_finding(db, finding_id, q)

    # requirement/law questions are answered from the KB alone - they do not
    # need an establishment context
    if any(k in q for k in ("requirement", "law", "rule", "section", "kb", "labour code")):
        return _answer_requirement(db, question)

    if establishment_id is None:
        return {
            "answer": "Please specify an establishment (or a finding) so I can ground the answer in verified records.",
            "grounded": False,
            "sources": [],
        }
    est = db.get(Establishment, establishment_id)
    if est is None:
        return {"answer": INSUFFICIENT, "grounded": False, "sources": []}

    if any(k in q for k in ("why", "flagged", "risk", "score", "priority")):
        return _answer_why_flagged(db, est)
    if any(k in q for k in ("evidence", "proof", "where", "document", "page")):
        return _answer_evidence(db, est)
    if any(k in q for k in ("inconsisten", "mismatch", "cross", "differ")):
        return _answer_inconsistencies(db, est)
    if any(k in q for k in ("verify", "next", "should i", "action", "recommend")):
        return _answer_next_steps(db, est)
    if any(k in q for k in ("summar", "overview", "case")):
        return _answer_summary(db, est)
    return _answer_summary(db, est)


def _fmt_findings(findings: list[Finding], limit: int = 5) -> str:
    lines = []
    for f in findings[:limit]:
        lines.append(
            f"- [{f.severity.upper()}] {f.title} "
            f"(type: {f.finding_type.replace('_', ' ')}, confidence {f.confidence:.2f})"
        )
    if len(findings) > limit:
        lines.append(f"... and {len(findings) - limit} more findings.")
    return "\n".join(lines)


def _answer_why_flagged(db: Session, est: Establishment) -> dict:
    risk = _current_risk(db, est.id)
    if risk is None:
        return {"answer": INSUFFICIENT, "grounded": False, "sources": []}
    factors = list(
        db.execute(select(RiskFactor).where(RiskFactor.risk_score_id == risk.id))
        .scalars()
        .all()
    )
    parts = [
        f"Inspection priority for {est.name} is {risk.score:.0f}/100 ({risk.priority}).",
        "",
        "Why flagged:",
    ]
    for fac in sorted(factors, key=lambda x: -x.points)[:5]:
        parts.append(f"- {fac.label}: +{fac.points:.1f} points")
    parts.append("")
    parts.append(_fmt_findings(_findings(db, est.id)))
    parts.append("")
    parts.append("This is a risk-prioritization signal, not a legal conclusion.")
    return {"answer": "\n".join(parts), "grounded": True, "sources": ["risk_score:" + risk.id]}


def _answer_evidence(db: Session, est: Establishment) -> dict:
    findings = _findings(db, est.id)
    if not findings:
        return {"answer": INSUFFICIENT, "grounded": False, "sources": []}
    parts = [f"Evidence for the {len(findings)} findings on {est.name}:"]
    sources: list[str] = []
    for f in findings[:5]:
        ev_desc = []
        for link in f.evidence_links[:2]:
            ev = link.evidence
            if ev is None:
                continue
            ev_desc.append(
                f"document {ev.document_id[:8]}, page {ev.page_number}, "
                f"text '{ev.extracted_text[:48]}'"
            )
            sources.append(f"evidence:{ev.id}")
        parts.append(f"- {f.title}: " + ("; ".join(ev_desc) or "see finding for evidence"))
    if len(findings) > 5:
        parts.append("... evidence for remaining findings is on each finding page.")
    return {"answer": "\n".join(parts), "grounded": True, "sources": sources}


def _answer_inconsistencies(db: Session, est: Establishment) -> dict:
    mismatches = [
        f for f in _findings(db, est.id)
        if f.finding_type in ("cross_doc_mismatch", "numeric_inconsistency")
    ]
    if not mismatches:
        return {
            "answer": f"No cross-document inconsistencies detected for {est.name}. " + INSUFFICIENT,
            "grounded": True,
            "sources": [],
        }
    parts = [f"Cross-document inconsistencies for {est.name} ({len(mismatches)}):"]
    for f in mismatches[:8]:
        parts.append(f"- {f.title} -> {f.recommended_verification}")
    return {"answer": "\n".join(parts), "grounded": True, "sources": [f"finding:{f.id}" for f in mismatches[:8]]}


def _answer_next_steps(db: Session, est: Establishment) -> dict:
    findings = _findings(db, est.id)
    if not findings:
        return {
            "answer": f"No open findings for {est.name}; routine review cadence applies.",
            "grounded": True,
            "sources": [],
        }
    steps = {f.recommended_verification for f in findings if f.recommended_verification}
    parts = [f"Suggested verification for {est.name}:"]
    for i, step in enumerate(sorted(steps)[:6], start=1):
        parts.append(f"{i}. {step}")
    parts.append("Record your verification outcome on each finding (verify/dismiss + note).")
    return {"answer": "\n".join(parts), "grounded": True, "sources": [f"finding:{f.id}" for f in findings[:6]]}


def _answer_summary(db: Session, est: Establishment) -> dict:
    risk = _current_risk(db, est.id)
    findings = _findings(db, est.id)
    by_type: dict[str, int] = {}
    for f in findings:
        by_type[f.finding_type] = by_type.get(f.finding_type, 0) + 1
    parts = [
        f"Case summary: {est.name} ({est.code}), {est.sector}, {est.district}, {est.state}.",
        f"Priority: {risk.score:.0f}/100 {risk.priority} (findings: {len(findings)})."
        if risk else "Priority: not yet scored.",
        "Finding mix: " + (", ".join(f"{k.replace('_',' ')}: {v}" for k, v in sorted(by_type.items())) or "none"),
        "Every finding links to page-level evidence and an approved requirement (where one exists).",
        "Final decision remains with the inspector.",
    ]
    return {"answer": "\n".join(parts), "grounded": True, "sources": [f"establishment:{est.id}"]}


def _answer_requirement(db: Session, question: str) -> dict:
    results = search_requirements(db, question)
    if not results:
        return {"answer": FALLBACK_MESSAGE, "grounded": False, "sources": []}
    parts = ["Approved (synthetic demo) requirements relevant to your question:"]
    for r in results[:4]:
        parts.append(
            f"- [{r['requirement_code']}] {r['title']} ({r['citation']}). {r['description'][:160]}"
        )
    parts.append(f"Disclaimer: {results[0]['disclaimer']}")
    return {
        "answer": "\n".join(parts),
        "grounded": True,
        "sources": [f"requirement:{r['requirement_code']}" for r in results[:4]],
    }


def _answer_about_finding(db: Session, finding_id: str, q: str) -> dict:
    finding = db.get(Finding, finding_id)
    if finding is None:
        return {"answer": INSUFFICIENT, "grounded": False, "sources": []}
    est = db.get(Establishment, finding.establishment_id)
    req = (
        db.get(ComplianceRequirement, finding.requirement_id)
        if finding.requirement_id
        else None
    )
    parts = [
        f"Finding: {finding.title}",
        f"Type: {finding.finding_type.replace('_', ' ')} | Severity: {finding.severity} | "
        f"Status: {finding.status}",
        f"Detail: {finding.description}",
    ]
    if req:
        parts.append(
            f"Verified requirement: [{req.requirement_code}] {req.title} "
            "(approved synthetic demo KB)"
        )
    else:
        parts.append(f"Verified requirement: {FALLBACK_MESSAGE}")
    parts.append(f"Suggested verification: {finding.recommended_verification}")
    if est:
        parts.append(f"Establishment: {est.name} ({est.code})")
    parts.append("System interpretation: potential compliance gap requiring verification.")
    return {"answer": "\n".join(parts), "grounded": True, "sources": [f"finding:{finding.id}"]}
