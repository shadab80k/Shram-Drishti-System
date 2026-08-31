"""Defect injection: the labelled ground truth of the golden dataset.

Every injected defect is recorded with a (establishment, defect_type, entity)
key so the evaluation harness can score each detector against exact labels.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DefectLabel:
    """One injected, human-verifiable ground-truth label."""

    defect_type: str  # missing_field | cross_doc_mismatch | numeric_inconsistency |
    #                     duplicate_record | date_inconsistency | missing_document
    entity: str = "ALL"  # employee code, or document type, or ALL
    period: str = ""
    detail: str = ""
    expected_detector: str = ""  # anomaly_type the detector should emit


@dataclass
class EstablishmentSpec:
    """Per-establishment generation spec (deterministic, seeded)."""

    code: str
    tier: str  # clean | low_confidence | missing_record | cross_doc_mismatch |
    #           repeated_issue | high_risk
    name: str
    district: str
    state: str
    sector: str
    employee_count: int
    labels: list[DefectLabel] = field(default_factory=list)
    noise_pct: int = 0  # OCR degradation for low_confidence tier
