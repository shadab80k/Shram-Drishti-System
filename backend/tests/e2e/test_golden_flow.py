"""E2E: golden flow on a tiny seeded corpus.

corpus (rendered PNGs + GT) -> ingest -> OCR -> classify -> extract ->
normalize -> detectors -> requirement mapping -> risk score. Asserts the
whole chain behaves per AGENTS.md: clean stays clean, injected defects
surface with evidence and approved-KB requirement links, high-risk
establishments score above clean ones.
"""

from __future__ import annotations

import pytest

from app.services.documents import normalization
from app.services.documents.pipeline import ingest_corpus_document
from app.services.documents.synthetic.defects import EstablishmentSpec
from app.services.documents.synthetic.generator import (
    generate_establishment,
    write_corpus,
)
from app.services.knowledge_base.service import seed_knowledge_base


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    """Tiny corpus: one clean, one high-risk establishment."""
    from app.db.session import SessionLocal
    from app.models import Establishment
    from app.services.documents.orchestrator import analyze_all

    out_root = tmp_path_factory.mktemp("corpus")
    specs = [
        EstablishmentSpec(
            code="E2E-CLEAN", tier="clean", name="Clean Works", district="Indore",
            state="MP", sector="textiles", employee_count=12,
        ),
        EstablishmentSpec(
            code="E2E-HIGH", tier="high_risk", name="Risky Industries", district="Surat",
            state="Gujarat", sector="chemicals", employee_count=12,
        ),
    ]
    for i, spec in enumerate(specs):
        corpus = generate_establishment(spec, seed=99 + i)
        write_corpus(corpus, out_root)

    db = SessionLocal()
    seed_knowledge_base(db)
    codes = {}
    for spec in specs:
        est = Establishment(
            code=spec.code, name=spec.name, sector=spec.sector,
            district=spec.district, state=spec.state,
            employee_count_declared=spec.employee_count,
            ground_truth_tier=spec.tier,
            ground_truth_high_risk=spec.tier == "high_risk",
        )
        db.add(est)
        db.flush()
        codes[spec.code] = est.id
        for png in sorted((out_root / spec.code).glob("*.png")):
            import json

            gt = json.loads((out_root / spec.code / (png.name + ".gt.json")).read_text())
            descriptor = {
                "doc_type": gt.get("doc_type", "unknown"),
                "period": gt.get("period", ""),
                "image_key": f"{spec.code}/{png.name}",
                "page_number": 1,
                "noise_pct": 0,
            }
            # copy into the test storage root so ingest can find it
            from app.services.storage import get_storage

            get_storage().put(f"{spec.code}/{png.name}", png.read_bytes())
            get_storage().put(
                f"{spec.code}/{png.name}.gt.json",
                (out_root / spec.code / (png.name + ".gt.json")).read_bytes(),
            )
            ingest_corpus_document(db, est, descriptor)
        normalization.normalize_establishment(db, est.id)
        db.commit()

    result = analyze_all(db)
    db.close()
    return {"codes": codes, "summary": result}


def test_clean_establishment_has_no_defect_findings(seeded):
    from app.db.session import SessionLocal
    from app.models import Finding

    db = SessionLocal()
    clean_findings = db.query(Finding).filter(
        Finding.establishment_id == seeded["codes"]["E2E-CLEAN"],
        Finding.finding_type != "pattern_anomaly",
    ).count()
    db.close()
    assert clean_findings == 0


def test_high_risk_produces_expected_anomaly_types(seeded):
    from app.db.session import SessionLocal
    from app.models import Finding

    db = SessionLocal()
    findings = db.query(Finding).filter(
        Finding.establishment_id == seeded["codes"]["E2E-HIGH"]
    ).all()
    types = {f.finding_type for f in findings}
    db.close()

    assert "cross_doc_mismatch" in types
    assert "missing_field" in types
    assert "duplicate_record" in types
    assert "date_inconsistency" in types
    assert "numeric_inconsistency" in types or "repeated_issue" in types


def test_risk_orders_high_risk_above_clean(seeded):
    from app.db.session import SessionLocal
    from app.models import RiskScore

    db = SessionLocal()
    scores = {
        code: db.query(RiskScore)
        .filter(RiskScore.establishment_id == est_id, RiskScore.is_current.is_(True))
        .first()
        for code, est_id in seeded["codes"].items()
    }
    db.close()
    assert scores["E2E-HIGH"] is not None and scores["E2E-CLEAN"] is not None
    assert scores["E2E-HIGH"].score > scores["E2E-CLEAN"].score  # type: ignore[union-attr]
    assert scores["E2E-HIGH"].priority in ("HIGH", "CRITICAL")  # type: ignore[union-attr]
    assert scores["E2E-CLEAN"].priority == "LOW"  # type: ignore[union-attr]


def test_findings_cite_approved_requirement(seeded):
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models import ComplianceRequirement, Finding

    db = SessionLocal()
    rows = db.execute(
        select(Finding).where(
            Finding.establishment_id == seeded["codes"]["E2E-HIGH"],
            Finding.finding_type == "cross_doc_mismatch",
        )
    ).scalars().all()
    assert rows, "expected cross-doc findings on high-risk establishment"
    for f in rows:
        if f.rule_code:  # rule-mapped findings must link an approved requirement
            assert f.requirement_id is not None
            req = db.get(ComplianceRequirement, f.requirement_id)
            assert req is not None
            assert req.approval_status == "approved"
            assert req.requirement_code.startswith("REQ-")
    db.close()


def test_findings_have_hedged_language(seeded):
    from app.db.session import SessionLocal
    from app.models import Finding

    db = SessionLocal()
    findings = db.query(Finding).filter(
        Finding.establishment_id == seeded["codes"]["E2E-HIGH"]
    ).all()
    db.close()
    banned = ["guilty", "fraud confirmed", "violation proven", "illegal"]
    for f in findings:
        text = (f.title + " " + f.description).lower()
        for word in banned:
            assert word not in text


def test_evidence_chain_exists(seeded):
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models import Finding, FindingEvidence

    db = SessionLocal()
    finding = db.execute(
        select(Finding).where(
            Finding.establishment_id == seeded["codes"]["E2E-HIGH"],
            Finding.finding_type == "cross_doc_mismatch",
        )
    ).scalars().first()
    assert finding is not None, "expected a cross-doc finding"
    links = db.execute(
        select(FindingEvidence).where(FindingEvidence.finding_id == finding.id)
    ).scalars().all()
    shas = [link.evidence.document_sha256 for link in links]  # load inside session
    db.close()
    assert len(shas) >= 1, "cross-doc finding must link evidence"
    for sha in shas:
        assert sha  # provenance preserved
