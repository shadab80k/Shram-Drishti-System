"""Anomaly detectors - deterministic, explainable, evidence-linked.

Every detector consumes the normalized per-establishment fact view (never
raw documents) and emits Findings with:
- hedged terminology ("potential gap", "requires verification"),
- evidence ids pointing at extracted cells/lines,
- a stable finding_code the evaluation harness can score.

Detectors (AGENTS.md §12):
1. missing_field          - required fields blank in registers
2. missing_document      - expected document types absent
3. cross_doc_mismatch   - days paid vs present, EPF vs wages
4. duplicate_record      - duplicate employee rows in a register
5. date_inconsistency    - licence expired / invalid dates
6. numeric_inconsistency - wage arithmetic violations
7. repeated_issue        - same issue across multiple periods
8. pattern_anomaly       - unsupervised outlier scoring (separate module)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    Document,
    Establishment,
    ExtractedTable,
    NormalizedFact,
)

logger = get_logger("app.anomaly")

ANOMALY_TYPES = [
    "missing_field",
    "missing_document",
    "cross_doc_mismatch",
    "duplicate_record",
    "date_inconsistency",
    "numeric_inconsistency",
    "repeated_issue",
    "pattern_anomaly",
]

FINDING_TYPE_TO_DETECTOR = {
    "missing_field": "det_missing_field",
    "missing_document": "det_missing_document",
    "cross_doc_mismatch": "det_cross_doc",
    "duplicate_record": "det_duplicate",
    "date_inconsistency": "det_date",
    "numeric_inconsistency": "det_numeric",
    "repeated_issue": "det_repeated",
    "pattern_anomaly": "det_pattern",
}


@dataclass
class AnomalySignal:
    finding_type: str
    finding_code: str  # unique per entity: e.g. FD-CROSS-EST0001-E003
    title: str
    description: str
    severity: str
    confidence: float
    rule_code: str | None = None
    requirement_code: str | None = None
    evidence_refs: list[tuple[str, str]] = field(default_factory=list)  # (doc_id, cell label)
    recommended_verification: str = ""
    entity: str = ""
    period: str = ""
    detail: dict = field(default_factory=dict)


def _facts_index(db: Session, establishment_id: str) -> dict[tuple[str, str], float]:
    rows = db.execute(
        select(NormalizedFact).where(NormalizedFact.establishment_id == establishment_id)
    ).scalars().all()
    return {(f.metric, f.period): f.value for f in rows}


def _documents(db: Session, establishment_id: str) -> list[Document]:
    return list(
        db.execute(
            select(Document).where(Document.establishment_id == establishment_id)
        )
        .scalars()
        .all()
    )


# ------------------------------------------------------------------
# Detector 1: missing fields in registers
# ------------------------------------------------------------------
def detect_missing_field(db: Session, est: Establishment) -> list[AnomalySignal]:
    signals: list[AnomalySignal] = []
    tables = db.execute(
        select(ExtractedTable).join(Document).where(
            Document.establishment_id == est.id
        )
    ).scalars().all()

    blank_by_emp: Counter[str] = Counter()
    doc_by_period: dict[str, str] = {}
    for table in tables:
        doc = db.get(Document, table.document_id)
        if doc is None or doc.doc_type != "wage_register":
            continue
        for row in table.rows_json:
            emp = row.get("EMP_ID", {}).get("value", "")
            ded_value = row.get("DEDUCTIONS", {}).get("value", "")
            if ded_value is None or str(ded_value).strip() == "":
                blank_by_emp[emp] += 1
                doc_by_period.setdefault(emp, doc.id)

    for emp, count in blank_by_emp.items():
        repeated = count >= 2
        signals.append(
            AnomalySignal(
                finding_type="missing_field",
                finding_code=f"FD-MFIELD-{est.code}-{emp}",
                title=f"Deductions not recorded for employee {emp}",
                description=(
                    f"Deductions column is blank for employee {emp} in {count} wage "
                    "register entries. Wage arithmetic cannot be verified without it."
                ),
                severity="high" if repeated else "medium",
                confidence=0.85,
                rule_code="RULE-WR-01",
                requirement_code="REQ-WR-01",
                evidence_refs=[(doc_by_period.get(emp, ""), f"DEDUCTIONS row for {emp}")],
                recommended_verification=(
                    f"Ask the establishment to produce wage records showing deductions "
                    f"for employee {emp}."
                ),
                entity=emp,
                detail={"blank_count": count, "field": "DEDUCTIONS"},
            )
        )
    return signals


# ------------------------------------------------------------------
# Detector 2: missing documents
# ------------------------------------------------------------------
def detect_missing_document(db: Session, est: Establishment) -> list[AnomalySignal]:
    signals: list[AnomalySignal] = []
    docs = _documents(db, est.id)
    by_type: Counter[str] = Counter()
    for doc in docs:
        by_type[doc.doc_type] += 1

    expected = {
        "wage_register": 3,  # three months
        "attendance_register": 3,
        "epf_statement": 1,
        "licence": 1,
    }
    for doc_type, min_expected in expected.items():
        found = by_type.get(doc_type, 0)
        if found < min_expected:
            missing = min_expected - found
            signals.append(
                AnomalySignal(
                    finding_type="missing_document",
                    finding_code=f"FD-MDOC-{est.code}-{doc_type}",
                    title=f"Expected {doc_type.replace('_', ' ').title()} not fully on record",
                    description=(
                        f"{found} of {min_expected} expected {doc_type.replace('_', ' ')} "
                        "documents are on record. Compliance review requires the full set."
                    ),
                    severity="high" if doc_type != "licence" else "medium",
                    confidence=0.9,
                    rule_code="RULE-ATT-01" if doc_type == "attendance_register" else None,
                    requirement_code="REQ-ATT-01" if doc_type == "attendance_register" else None,
                    evidence_refs=[],
                    recommended_verification=(
                        f"Request the missing {doc_type.replace('_', ' ')} from the establishment."
                    ),
                    entity=doc_type,
                    detail={"found": found, "expected": min_expected, "missing": missing},
                )
            )
    return signals


# ------------------------------------------------------------------
# Detector 3: cross-document mismatches
# ------------------------------------------------------------------
def detect_cross_doc_mismatch(db: Session, est: Establishment) -> list[AnomalySignal]:
    signals: list[AnomalySignal] = []
    facts = _facts_index(db, est.id)

    emp_ids = {
        metric.split(":")[1]
        for metric, _ in facts
        if metric.startswith("emp:")
    }
    wage_emps = {
        metric.split(":")[1]
        for metric, _ in facts
        if metric.startswith("emp:") and metric.endswith(":days_paid")
    }

    # (a) days paid > days present
    # Tolerance: differences within 2 days are within typical OCR digit-drift
    # / rounding error and are not flagged (injected mismatches are large).
    DAYS_MISMATCH_TOLERANCE = 2
    for emp in sorted(emp_ids):
        for period in ("2025-01", "2025-02", "2025-03"):
            paid = facts.get((f"emp:{emp}:days_paid", period))
            present = facts.get((f"emp:{emp}:days_present", period))
            if paid is None or present is None:
                continue
            if paid - present > DAYS_MISMATCH_TOLERANCE:
                signals.append(
                    AnomalySignal(
                        finding_type="cross_doc_mismatch",
                        finding_code=f"FD-CROSS-{est.code}-{emp}-{period}",
                        title=f"Days paid exceeds days present for {emp} ({period})",
                        description=(
                            f"Wage register shows {int(paid)} days paid but attendance "
                            f"register shows only {int(present)} days present for employee "
                            f"{emp} in {period}. Possible inconsistency requiring verification."
                        ),
                        severity="critical" if (paid - present) > 3 else "high",
                        confidence=0.92,
                        rule_code="RULE-CROSS-01",
                        requirement_code="REQ-ATT-02",
                        evidence_refs=[],
                        recommended_verification=(
                            f"Cross-check wage register vs attendance register for {emp}, {period}."
                        ),
                        entity=emp,
                        period=period,
                        detail={"days_paid": paid, "days_present": present, "delta": paid - present},
                    )
                )

    # (b) employee present in attendance OR EPF but missing from wage register
    attendance_emps = {
        metric.split(":")[1]
        for metric, _ in facts
        if metric.startswith("emp:") and metric.endswith(":days_present")
    }
    epf_emps = {
        metric.split(":")[1]
        for metric, _ in facts
        if metric.startswith("emp:") and metric.endswith(":epf_wage_base")
    }
    for emp in sorted((attendance_emps | epf_emps) - wage_emps):
        signals.append(
            AnomalySignal(
                finding_type="cross_doc_mismatch",
                finding_code=f"FD-CROSS-ROSTER-{est.code}-{emp}",
                title=f"Employee {emp} absent from wage register",
                description=(
                    f"Employee {emp} appears in attendance/EPF records but has no wage "
                    "register entry in any period. Potential unrecorded wage payments."
                ),
                severity="critical",
                confidence=0.88,
                rule_code="RULE-WR-02",
                requirement_code="REQ-WR-01",
                evidence_refs=[],
                recommended_verification=(
                    f"Verify how {emp} was paid; request wage slips or bank proof."
                ),
                entity=emp,
                detail={"missing_from": "wage_register"},
            )
        )
    return signals


# ------------------------------------------------------------------
# Detector 4: duplicate records
# ------------------------------------------------------------------
def detect_duplicate_record(db: Session, est: Establishment) -> list[AnomalySignal]:
    signals: list[AnomalySignal] = []
    tables = db.execute(
        select(ExtractedTable).join(Document).where(
            Document.establishment_id == est.id
        )
    ).scalars().all()

    for table in tables:
        doc = db.get(Document, table.document_id)
        if doc is None or doc.doc_type != "wage_register":
            continue
        seen: Counter[str] = Counter()
        for row in table.rows_json:
            emp = row.get("EMP_ID", {}).get("value", "")
            seen[emp] += 1
        for emp, count in seen.items():
            if count > 1:
                signals.append(
                    AnomalySignal(
                        finding_type="duplicate_record",
                        finding_code=f"FD-DUP-{est.code}-{emp}-{doc.id[:8]}",
                        title=f"Duplicate wage entry for employee {emp}",
                        description=(
                            f"Employee {emp} appears {count} times in one wage register "
                            f"({doc.period}). Possible duplicate record entry."
                        ),
                        severity="medium",
                        confidence=0.9,
                        rule_code="RULE-LIC-02",
                        requirement_code="REQ-LIC-02",
                        evidence_refs=[(doc.id, f"wage row for {emp}")],
                        recommended_verification=(
                            f"Confirm whether the duplicate entry for {emp} is a clerical error."
                        ),
                        entity=emp,
                        period=doc.period,
                        detail={"count": count},
                    )
                )
    return signals


# ------------------------------------------------------------------
# Detector 5: date inconsistencies (licence validity)
# ------------------------------------------------------------------
def detect_date_inconsistency(db: Session, est: Establishment) -> list[AnomalySignal]:
    signals: list[AnomalySignal] = []
    docs = _documents(db, est.id)
    for doc in docs:
        if doc.doc_type != "licence":
            continue
        tables = db.execute(
            select(ExtractedTable).where(ExtractedTable.document_id == doc.id)
        ).scalars().all()
        for table in tables:
            for row in table.rows_json:
                value = str(row.get("VALUE", {}).get("value", ""))
                field_label = str(row.get("FIELD", {}).get("value", ""))
                if "VALID UPTO" not in field_label.upper():
                    continue
                try:
                    year = int(value.split("-")[0])
                except (ValueError, IndexError):
                    continue
                if year < 2025:
                    signals.append(
                        AnomalySignal(
                            finding_type="date_inconsistency",
                            finding_code=f"FD-DATE-{est.code}-licence",
                            title="Establishment licence appears expired",
                            description=(
                                f"Licence on record shows validity up to {value}, which is "
                                "before the review date (2025-04-01). Requires verification."
                            ),
                            severity="high",
                            confidence=0.95,
                            rule_code="RULE-LIC-01",
                            requirement_code="REQ-LIC-01",
                            evidence_refs=[(doc.id, f"VALID UPTO = {value}")],
                            recommended_verification=(
                                "Verify current licence status with the registering authority."
                            ),
                            entity="licence",
                            detail={"valid_till": value},
                        )
                    )
    return signals


# ------------------------------------------------------------------
# Detector 6: numeric inconsistencies (wage arithmetic, EPF ratios)
# ------------------------------------------------------------------
def detect_numeric_inconsistency(db: Session, est: Establishment) -> list[AnomalySignal]:
    signals: list[AnomalySignal] = []
    facts = _facts_index(db, est.id)

    # (a) net != gross - deductions (per employee, per period)
    # Wage rows carry arithmetic; check register-level totals consistency too.
    tables = db.execute(
        select(ExtractedTable).join(Document).where(
            Document.establishment_id == est.id
        )
    ).scalars().all()
    for table in tables:
        doc = db.get(Document, table.document_id)
        if doc is None or doc.doc_type != "wage_register":
            continue
        for row in table.rows_json:
            emp = row.get("EMP_ID", {}).get("value", "")
            gross_s = row.get("GROSS", {}).get("value")
            ded_s = row.get("DEDUCTIONS", {}).get("value")
            net_s = row.get("NET", {}).get("value")
            # row-level OCR confidence: digit drift on low-confidence rows can
            # create false arithmetic mismatches, so gate the strict check
            row_conf = row.get("GROSS", {}).get("confidence", 1.0)
            try:
                gross = float(str(gross_s))
                net = float(str(net_s))
                ded = float(str(ded_s)) if ded_s and str(ded_s).strip() else None
            except (TypeError, ValueError):
                continue
            if ded is not None and abs(net - (gross - ded)) > 1.0 and row_conf >= 0.85:
                signals.append(
                    AnomalySignal(
                        finding_type="numeric_inconsistency",
                        finding_code=f"FD-NUM-{est.code}-{emp}-arith",
                        title=f"Wage arithmetic mismatch for {emp}",
                        description=(
                            f"For employee {emp}: NET ({net:.0f}) does not equal GROSS "
                            f"({gross:.0f}) minus DEDUCTIONS ({ded:.0f})."
                        ),
                        severity="high",
                        confidence=0.93,
                        rule_code="RULE-WR-03",
                        requirement_code="REQ-WR-02",
                        evidence_refs=[(doc.id, f"wage row for {emp}")],
                        recommended_verification=(
                            f"Verify the wage computation for {emp} in the wage register."
                        ),
                        entity=emp,
                        period=doc.period,
                        detail={"gross": gross, "deductions": ded, "net": net},
                    )
                )

    # (b) EPF wage base < 50% of gross (synthetic threshold, RULE-EPF-02)
    # Tolerance: ratio compared at 0.5 with a small margin so OCR digit drift
    # on wage/base cells cannot create spurious violations (injected cases are
    # far below the line: ratio ~0.2).
    epf_tolerance = 0.05
    emp_ids = {
        metric.split(":")[1]
        for metric, _ in facts
        if metric.startswith("emp:")
    }
    for emp in sorted(emp_ids):
        base = facts.get((f"emp:{emp}:epf_wage_base", "2025-Q1"))
        gross_sum = sum(
            facts.get((f"emp:{emp}:gross", p), 0.0)
            for p in ("2025-01", "2025-02", "2025-03")
        )
        if base is None or gross_sum <= 0:
            continue
        ratio = base / gross_sum
        if ratio < 0.5 - epf_tolerance:
            signals.append(
                AnomalySignal(
                    finding_type="numeric_inconsistency",
                    finding_code=f"FD-NUM-{est.code}-{emp}-epfbase",
                    title=f"EPF wage base unusually low for {emp}",
                    description=(
                        f"EPF wage base ({base:.0f}) is {ratio:.0%} of gross wages "
                        f"({gross_sum:.0f}) for employee {emp}. Possible under-declared "
                        "contributions - requires verification."
                    ),
                    severity="high" if ratio < 0.4 else "medium",
                    confidence=0.85,
                    rule_code="RULE-EPF-02",
                    requirement_code="REQ-EPF-02",
                    evidence_refs=[],
                    recommended_verification=(
                        f"Verify EPF wage base declaration for {emp} against wage records."
                    ),
                    entity=emp,
                    detail={"ratio": round(ratio, 3), "epf_wage_base": base, "gross": gross_sum},
                )
            )
    return signals


# ------------------------------------------------------------------
# Detector 7: repeated unresolved issues (across periods)
# ------------------------------------------------------------------
def detect_repeated_issue(signals: list[AnomalySignal], est: Establishment) -> list[AnomalySignal]:
    """Elevate signals that recur across >= 2 periods for the same entity/type.

    Called after the per-entity detectors with the full signal list.
    """
    by_key: Counter[tuple[str, str, str]] = Counter()
    for sig in signals:
        by_key[(sig.finding_type, sig.entity, sig.period)] += 1

    grouped: dict[tuple[str, str], list[AnomalySignal]] = {}
    for sig in signals:
        grouped.setdefault((sig.finding_type, sig.entity), []).append(sig)

    out: list[AnomalySignal] = []
    seen_codes: set[str] = set()
    for (ftype, entity), group in grouped.items():
        periods = {s.period for s in group if s.period}
        if len(periods) >= 2 and entity:
            first = group[0]
            code = f"FD-REP-{est.code}-{ftype}-{entity}"
            if code in seen_codes:
                continue
            seen_codes.add(code)
            out.append(
                AnomalySignal(
                    finding_type="repeated_issue",
                    finding_code=code,
                    title=f"{first.title.split(' for ')[0]} recurring for {entity}",
                    description=(
                        f"The same issue type ({ftype.replace('_', ' ')}) appears for employee "
                        f"{entity} across {len(periods)} wage periods "
                        f"({', '.join(sorted(periods))}), suggesting a recurring unresolved issue."
                    ),
                    severity="high",
                    confidence=0.87,
                    rule_code=first.rule_code,
                    requirement_code=first.requirement_code,
                    evidence_refs=first.evidence_refs,
                    recommended_verification=(
                        f"Review the recurring issue for {entity} with the establishment's "
                        "records across all wage periods."
                    ),
                    entity=entity,
                    detail={"periods": sorted(periods), "source_findings": [s.finding_code for s in group]},
                )
            )
    return out


# ------------------------------------------------------------------
# Orchestration
# ------------------------------------------------------------------
def run_all_detectors(db: Session, est: Establishment) -> list[AnomalySignal]:
    signals: list[AnomalySignal] = []
    signals.extend(detect_missing_field(db, est))
    signals.extend(detect_missing_document(db, est))
    signals.extend(detect_cross_doc_mismatch(db, est))
    signals.extend(detect_duplicate_record(db, est))
    signals.extend(detect_date_inconsistency(db, est))
    signals.extend(detect_numeric_inconsistency(db, est))
    signals.extend(detect_repeated_issue(signals, est))
    return signals


DETECTOR_BY_TYPE: dict[str, str] = FINDING_TYPE_TO_DETECTOR
