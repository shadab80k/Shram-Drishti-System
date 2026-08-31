"""Unit tests: risk engine (pure, deterministic, explainable)."""

from __future__ import annotations

from app.services.risk.engine import RiskInputFinding, score_establishment_risk


def _f(fid: str, ftype: str, severity: str, conf: float = 0.9) -> RiskInputFinding:
    return RiskInputFinding(finding_id=fid, finding_type=ftype, severity=severity, confidence=conf)


def test_empty_findings_low_score():
    result = score_establishment_risk([])
    assert result.score <= 10
    assert result.priority == "LOW"
    assert result.explanation


def test_severity_and_weights_ordering():
    light = score_establishment_risk([_f("1", "missing_field", "medium")])
    heavy = score_establishment_risk([_f("2", "cross_doc_mismatch", "critical")])
    assert heavy.score > light.score
    assert heavy.priority != "LOW"


def test_factor_decomposition_sums_to_score():
    findings = [
        _f("1", "cross_doc_mismatch", "critical"),
        _f("2", "missing_document", "high", conf=0.7),
        _f("3", "duplicate_record", "medium"),
    ]
    result = score_establishment_risk(findings)
    total = 5.0 + sum(f.points for f in result.factors)
    assert abs(min(100.0, total) - result.score) < 0.05


def test_confidence_discounts_points():
    high_conf = score_establishment_risk([_f("1", "duplicate_record", "high", conf=0.95)])
    low_conf = score_establishment_risk([_f("2", "duplicate_record", "high", conf=0.5)])
    assert high_conf.score > low_conf.score


def test_ocr_penalty_applied():
    clean = score_establishment_risk([], ocr_conf_mean=0.98)
    noisy = score_establishment_risk([], ocr_conf_mean=0.6)
    assert noisy.score > clean.score
    assert any(f.factor_key == "extraction_quality" for f in noisy.factors)


def test_score_capped_at_100():
    many = [
        _f(str(i), "cross_doc_mismatch", "critical") for i in range(10)
    ]
    result = score_establishment_risk(many)
    assert result.score == 100.0
    assert result.priority == "CRITICAL"


def test_deterministic_reproducible():
    findings = [_f("1", "numeric_inconsistency", "high"), _f("2", "repeated_issue", "medium")]
    a = score_establishment_risk(findings)
    b = score_establishment_risk(findings)
    assert a.score == b.score
    assert [f.factor_key for f in a.factors] == [f.factor_key for f in b.factors]


def test_priority_bands():
    assert score_establishment_risk([]).priority == "LOW"
    critical = score_establishment_risk([_f(str(i), "cross_doc_mismatch", "critical") for i in range(5)])
    assert critical.priority == "CRITICAL"
