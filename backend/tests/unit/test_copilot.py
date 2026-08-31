"""Unit tests: copilot grounding - it must never invent, always cite or refuse."""

from __future__ import annotations

from app.services.copilot.service import INSUFFICIENT, answer_question
from app.services.knowledge_base.service import FALLBACK_MESSAGE, seed_knowledge_base


def _make_establishment(db, code, with_finding=False):
    from app.models import Establishment, Finding, RiskScore

    est = Establishment(code=code, name=f"Est {code}", sector="s")
    db.add(est)
    db.flush()
    if with_finding:
        db.add(
            Finding(
                establishment_id=est.id,
                finding_code=f"FD-{code}-1",
                finding_type="cross_doc_mismatch",
                title="Days paid exceeds days present",
                severity="high",
                recommended_verification="Verify with employer.",
            )
        )
        db.add(
            RiskScore(
                establishment_id=est.id,
                score=70.0,
                priority="HIGH",
                is_current=True,
                explanation="Risk Score: 70/100 - HIGH",
                recommended_next_step="Verify cited records.",
            )
        )
    db.commit()
    return est


def test_unknown_establishment_refuses(db):
    result = answer_question(db, "why flagged?", establishment_id="nope")
    assert result["answer"] == INSUFFICIENT
    assert result["grounded"] is False


def test_question_without_establishment_asks_for_context(db):
    result = answer_question(db, "hello")
    assert "specify" in result["answer"].lower()


def test_why_flagged_grounded(db):
    est = _make_establishment(db, "COP-1", with_finding=True)
    result = answer_question(db, "why was this flagged?", establishment_id=est.id)
    assert result["grounded"] is True
    assert est.code in result["answer"] or est.name in result["answer"]


def test_requirement_search_ungrounded_falls_back(db):
    seed_knowledge_base(db)
    result = answer_question(db, "which requirement about quantum teleportation?")
    assert result["answer"] == FALLBACK_MESSAGE
    assert result["grounded"] is False


def test_requirement_search_grounded_and_cited(db):
    seed_knowledge_base(db)
    result = answer_question(db, "which requirement relates to wage register records?")
    assert result["grounded"] is True
    assert "REQ-" in result["answer"]
    assert "Synthetic Demo KB" in result["answer"]
