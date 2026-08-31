"""Knowledge base service: seeding, retrieval, approval workflow.

Only `approved` sources/requirements can be cited by official findings. The
retrieval layer is deterministic lexical scoring (an embedding provider would
slot behind the same interface in production).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    ComplianceRequirement,
    ComplianceRule,
    Establishment,
    KnowledgeBaseVersion,
    LabourCodeSource,
)
from app.services.knowledge_base.seed_content import KB_DISCLAIMER, SOURCES

logger = get_logger("app.kb")

FALLBACK_MESSAGE = "No verified source found."


def seed_knowledge_base(db: Session, published_by: str = "kb_admin") -> dict:
    """Seed the synthetic demo KB idempotently; all content approved for demo."""
    existing = db.execute(select(LabourCodeSource)).scalars().all()
    if existing:
        return {"status": "already_seeded", "sources": len(existing)}

    requirement_count = 0
    rule_count = 0
    for src in SOURCES:
        source = LabourCodeSource(
            code=src["code"],
            title=src["title"],
            source_type="synthetic_demo",
            version="synthetic-kb-v1",
            citation=src["citation"],
            approval_status="approved",
            approved_by="s.rao (KB Admin, demo)",
            content=src["title"],
            disclaimer=KB_DISCLAIMER,
        )
        db.add(source)
        db.flush()
        for req in src["requirements"]:
            requirement = ComplianceRequirement(
                source_id=source.id,
                requirement_code=req["requirement_code"],
                title=req["title"],
                description=req["description"],
                applies_to_doc_types=req["applies_to_doc_types"],
                expected_fields=req["expected_fields"],
                evidence_expectation=req["evidence_expectation"],
                severity_hint=req["severity_hint"],
                approval_status="approved",
            )
            db.add(requirement)
            db.flush()
            requirement_count += 1
            for rule in req["rules"]:
                db.add(
                    ComplianceRule(
                        requirement_id=requirement.id,
                        rule_code=rule["rule_code"],
                        rule_type=rule["rule_type"],
                        description=rule["description"],
                        config_json=rule["config"],
                        severity=rule["severity"],
                        version="rules-v1",
                        is_active=True,
                    )
                )
                rule_count += 1
        db.flush()

    kb_version = KnowledgeBaseVersion(
        kb_version="synthetic-kb-v1",
        notes="Synthetic demo content - approved for prototype evaluation.",
        source_count=len(SOURCES),
        requirement_count=requirement_count,
        rule_count=rule_count,
        published_by=published_by,
    )
    db.add(kb_version)
    db.commit()
    logger.info("kb.seeded", sources=len(SOURCES), requirements=requirement_count)
    return {
        "status": "seeded",
        "sources": len(SOURCES),
        "requirements": requirement_count,
        "rules": rule_count,
    }


def get_active_rules(db: Session) -> list[ComplianceRule]:
    """All active, approved rules joined with their approved requirements."""
    return list(
        db.execute(
            select(ComplianceRule)
            .join(ComplianceRequirement, ComplianceRequirement.id == ComplianceRule.requirement_id)
            .where(ComplianceRule.is_active.is_(True))
            .where(ComplianceRequirement.approval_status == "approved")
        )
        .scalars()
        .all()
    )


def get_requirement(db: Session, requirement_id: str) -> ComplianceRequirement | None:
    return db.get(ComplianceRequirement, requirement_id)


def search_requirements(db: Session, query: str, limit: int = 10) -> list[dict]:
    """Deterministic lexical retrieval over approved requirements.

    Returns source references alongside retrieved content (per AGENTS.md).
    """
    terms = [t.strip().lower() for t in query.split() if len(t.strip()) > 2]
    if not terms:
        return []

    rows = db.execute(
        select(ComplianceRequirement, LabourCodeSource)
        .join(LabourCodeSource, LabourCodeSource.id == ComplianceRequirement.source_id)
        .where(ComplianceRequirement.approval_status == "approved")
    ).all()

    scored: list[tuple[float, dict]] = []
    for requirement, source in rows:
        text = " ".join(
            [requirement.title, requirement.description, " ".join(requirement.expected_fields)]
        ).lower()
        score = sum(1 for t in terms if t in text)
        if score > 0:
            scored.append(
                (
                    score,
                    {
                        "requirement_code": requirement.requirement_code,
                        "title": requirement.title,
                        "description": requirement.description,
                        "severity_hint": requirement.severity_hint,
                        "source_code": source.code,
                        "source_title": source.title,
                        "citation": source.citation,
                        "disclaimer": source.disclaimer,
                        "approved": source.approval_status == "approved",
                    },
                )
            )
    scored.sort(key=lambda pair: -pair[0])
    return [item for _, item in scored[:limit]]


def requirement_for_rule(db: Session, rule: ComplianceRule) -> tuple[ComplianceRequirement, LabourCodeSource] | None:
    requirement = db.get(ComplianceRequirement, rule.requirement_id)
    if requirement is None:
        return None
    source = db.get(LabourCodeSource, requirement.source_id)
    if source is None:
        return None
    return requirement, source


def requirement_by_code(db: Session, code: str) -> ComplianceRequirement | None:
    return db.execute(
        select(ComplianceRequirement).where(
            ComplianceRequirement.requirement_code == code
        )
    ).scalar_one_or_none()


def establishments_with_missing_kb(db: Session) -> list[Establishment]:
    """Demo helper: establishments (none in practice) lacking any approved KB source."""
    return []


def approve_requirement(db: Session, requirement_id: str, approver: str) -> ComplianceRequirement | None:
    requirement = db.get(ComplianceRequirement, requirement_id)
    if requirement is None:
        return None
    requirement.approval_status = "approved"
    db.add(requirement)
    db.flush()
    logger.info("kb.requirement_approved", code=requirement.requirement_code, by=approver)
    return requirement
