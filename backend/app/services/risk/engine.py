"""Explainable risk scoring (deterministic, versioned: risk-v1).

The PRODUCTION scoring path. Every point of the 0-100 score is decomposed into
weighted factors, each traceable to findings -> evidence. No black boxes here
by design (AGENTS.md §13: inspection priority, never probability of guilt).

Factor weights are loaded from a versioned JSON config so they can be tuned
and compared between versions (evaluation harness measures both).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import get_settings

RISK_CONFIG = {
    "version": "risk-v1",
    "base_score": 5.0,
    "max_score": 100.0,
    "severity_points": {"low": 6.0, "medium": 12.0, "high": 22.0, "critical": 30.0},
    # weight multiplies the summed severity points of that finding type
    "type_weights": {
        "missing_document": 1.3,
        "cross_doc_mismatch": 1.25,
        "numeric_inconsistency": 1.0,
        "missing_field": 0.9,
        "duplicate_record": 0.7,
        "date_inconsistency": 1.1,
        "repeated_issue": 1.2,
        "pattern_anomaly": 0.8,
    },
    "confidence_adjust": {
        # scale factor applied to a finding's points by its confidence band
        "high": 1.0,    # conf >= 0.85
        "medium": 0.85,  # 0.6..0.85
        "low": 0.6,     # < 0.6
    },
    "ocr_confidence_penalty_max": 8.0,  # low OCR confidence adds risk (info quality)
    "pattern_score_weight": 12.0,       # pattern anomaly score 0..1 scaled
    "priority_bands": [
        (75.0, "CRITICAL"),
        (55.0, "HIGH"),
        (35.0, "MEDIUM"),
        (0.0, "LOW"),
    ],
}


@dataclass
class RiskInputFinding:
    finding_id: str
    finding_type: str
    severity: str
    confidence: float


@dataclass
class RiskFactorOut:
    factor_key: str
    label: str
    points: float
    weight: float
    raw_value: float
    finding_ids: list[str] = field(default_factory=list)


@dataclass
class RiskResult:
    score: float
    priority: str
    factors: list[RiskFactorOut]
    explanation: str
    recommended_next_step: str
    score_version: str
    model_name: str = "deterministic-weighted"
    ocr_confidence_penalty: float = 0.0


def load_risk_config() -> dict:
    """Load versioned risk config from settings dir if present, else default."""
    settings = get_settings()
    config_path = Path(settings.model_dir) / f"{settings.risk_config_version}.json"
    if config_path.exists():
        return json.loads(config_path.read_text(encoding="utf-8"))
    return RISK_CONFIG


def _confidence_band(conf: float) -> str:
    if conf >= 0.85:
        return "high"
    if conf >= 0.6:
        return "medium"
    return "low"


def score_establishment_risk(
    findings: list[RiskInputFinding],
    ocr_conf_mean: float | None = None,
    pattern_score: float | None = None,
    config: dict | None = None,
) -> RiskResult:
    """Pure function: findings -> explainable score. Fully unit-testable."""
    cfg = config or load_risk_config()
    severity_points: dict[str, float] = cfg["severity_points"]
    type_weights: dict[str, float] = cfg["type_weights"]
    conf_bands: dict[str, float] = cfg["confidence_adjust"]

    factor_map: dict[str, RiskFactorOut] = {}

    def bump(key: str, label: str, points: float, weight: float, raw: float, finding_id: str | None = None) -> None:
        slot = factor_map.setdefault(
            key, RiskFactorOut(key, label, 0.0, weight, raw, [])
        )
        slot.points += points
        if finding_id:
            slot.finding_ids.append(finding_id)

    for f in findings:
        sev = severity_points.get(f.severity, 6.0)
        w = type_weights.get(f.finding_type, 1.0)
        band = conf_bands[_confidence_band(f.confidence)]
        points = sev * w * band
        label = f"{f.finding_type.replace('_', ' ').title()} findings"
        bump(f.finding_type, label, points, w, sev, f.finding_id)

    if pattern_score is not None:
        pts = cfg["pattern_score_weight"] * min(1.0, max(0.0, pattern_score))
        bump("pattern_anomaly_score", "Unsupervised pattern-anomaly score", pts, cfg["pattern_score_weight"], pattern_score)

    ocr_penalty = 0.0
    if ocr_conf_mean is not None and ocr_conf_mean < 0.85:
        ocr_penalty = round(cfg["ocr_confidence_penalty_max"] * (0.85 - ocr_conf_mean) / 0.85, 2)
        bump(
            "extraction_quality",
            "Low extraction/OCR confidence (information quality)",
            ocr_penalty,
            1.0,
            round(ocr_conf_mean, 3),
        )

    total = cfg["base_score"] + sum(f.points for f in factor_map.values())
    score = min(cfg["max_score"], round(total, 1))

    priority = "LOW"
    for threshold, label in cfg["priority_bands"]:
        if score >= threshold:
            priority = label
            break

    factors = sorted(factor_map.values(), key=lambda f: -f.points)
    top = factors[:4] if factors else []
    why_lines = [f"{f.label}: +{f.points:.1f}" for f in top]
    explanation = (
        f"Risk Score: {score:.0f}/100 - {priority}\n\nFactors:\n"
        + ("\n".join(f"- {line}" for line in why_lines) or "- No significant factors")
    )
    if ocr_penalty:
        explanation += f"\n- Low OCR confidence penalty: +{ocr_penalty:.1f}"

    recommended = (
        "Verify the cited records with the establishment before any further action."
        if factors
        else "No significant anomalies detected; routine review cadence applies."
    )

    return RiskResult(
        score=score,
        priority=priority,
        factors=factors,
        explanation=explanation,
        recommended_next_step=recommended,
        score_version=cfg["version"],
        ocr_confidence_penalty=ocr_penalty,
    )
