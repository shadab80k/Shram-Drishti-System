"""Establishment feature store - the data-science layer.

30+ engineered features per establishment, computed from the normalized fact
view + document metadata. Consumed by:
- the IsolationForest pattern-anomaly detector (unsupervised),
- the ML risk benchmark (supervised, GradientBoosting),
- evaluation/calibration analyses.

Every feature is a float; missing inputs are imputed explicitly (documented
per feature) so models see a complete, deterministic matrix.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, Establishment, NormalizedFact

PERIODS = ("2025-01", "2025-02", "2025-03")


def _safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def compute_features(db: Session, est: Establishment) -> dict[str, float]:
    """Compute the full feature vector for one establishment."""
    facts = {
        (f.metric, f.period): f.value
        for f in db.execute(
            select(NormalizedFact).where(NormalizedFact.establishment_id == est.id)
        ).scalars().all()
    }
    docs = list(
        db.execute(select(Document).where(Document.establishment_id == est.id)).scalars().all()
    )
    doc_types: dict[str, int] = {}
    for doc in docs:
        doc_types[doc.doc_type] = doc_types.get(doc.doc_type, 0) + 1

    # --- roster-level features -------------------------------------------
    present_emps = {
        m.split(":")[1]
        for (m, p) in facts
        if m.startswith("emp:") and m.endswith(":days_present")
    }
    wage_emps = {
        m.split(":")[1]
        for (m, p) in facts
        if m.startswith("emp:") and m.endswith(":days_paid")
    }
    epf_emps = {
        m.split(":")[1]
        for (m, p) in facts
        if m.startswith("emp:") and m.endswith(":epf_wage_base")
    }

    n_attendance = len(present_emps)
    n_wage = len(wage_emps)
    n_epf = len(epf_emps)

    feat: dict[str, float] = {}
    feat["roster_size"] = float(max(n_attendance, n_wage, n_epf))
    feat["wage_vs_attendance_roster_ratio"] = _safe_div(n_wage, n_attendance)
    feat["epf_vs_wage_roster_ratio"] = _safe_div(n_epf, n_wage)
    feat["missing_from_wage_count"] = float(len(present_emps - wage_emps))
    feat["missing_from_epf_count"] = float(len(wage_emps - epf_emps))

    # --- period totals -----------------------------------------------------
    gross_totals = [facts.get(("wage_total_gross", p), 0.0) for p in PERIODS]
    net_totals = [facts.get(("wage_total_net", p), 0.0) for p in PERIODS]
    days_paid_totals = [facts.get(("days_paid_total", p), 0.0) for p in PERIODS]
    days_present_totals = [facts.get(("days_present_total", p), 0.0) for p in PERIODS]

    feat["gross_total"] = sum(gross_totals)
    feat["gross_period_std"] = _std(gross_totals)
    feat["gross_period_trend"] = _trend(gross_totals)
    feat["net_to_gross_ratio"] = _safe_div(sum(net_totals), sum(gross_totals))
    feat["days_paid_vs_present_total_delta"] = sum(days_paid_totals) - sum(days_present_totals)
    feat["days_paid_vs_present_ratio"] = _safe_div(
        sum(days_paid_totals), sum(days_present_totals)
    )

    epf_base_total = facts.get(("epf_wage_base_total", "2025-Q1"), 0.0)
    epf_contrib_total = facts.get(("epf_contrib_total", "2025-Q1"), 0.0)
    feat["epf_base_to_gross_ratio"] = _safe_div(epf_base_total, sum(gross_totals))
    feat["epf_contrib_to_base_ratio"] = _safe_div(epf_contrib_total, epf_base_total)
    feat["epf_base_per_employee"] = _safe_div(epf_base_total, max(n_epf, 1))

    # --- per-employee distributions ----------------------------------------
    emp_days_present = [
        facts.get((f"emp:{e}:days_present", p), 0.0)
        for e in present_emps
        for p in PERIODS
    ]
    emp_days_paid = [
        facts.get((f"emp:{e}:days_paid", p), 0.0)
        for e in wage_emps for p in PERIODS
    ]
    emp_gross = [
        facts.get((f"emp:{e}:gross", p), 0.0)
        for e in wage_emps
        for p in PERIODS
    ]
    feat["days_present_mean"] = _mean(emp_days_present)
    feat["days_present_std"] = _std(emp_days_present)
    feat["days_paid_mean"] = _mean(emp_days_paid)
    feat["days_paid_std"] = _std(emp_days_paid)
    feat["employee_gross_mean"] = _mean(emp_gross)
    feat["employee_gross_std"] = _std(emp_gross)
    feat["employee_gross_gini"] = _gini(emp_gross)

    # per-employee paid>present violations
    violations = 0
    delta_sum = 0.0
    for e in present_emps & wage_emps:
        for p in PERIODS:
            paid = facts.get((f"emp:{e}:days_paid", p), 0.0)
            present = facts.get((f"emp:{e}:days_present", p), 0.0)
            if paid > present:
                violations += 1
                delta_sum += paid - present
    feat["days_violation_count"] = float(violations)
    feat["days_violation_total_delta"] = delta_sum
    feat["days_violation_rate"] = _safe_div(
        violations, len(present_emps & wage_emps) * len(PERIODS)
    )

    # EPF base ratio distribution
    base_ratios: list[float] = []
    for e in wage_emps & epf_emps:
        gross_sum = sum(facts.get((f"emp:{e}:gross", p), 0.0) for p in PERIODS)
        base = facts.get((f"emp:{e}:epf_wage_base", "2025-Q1"), 0.0)
        if gross_sum > 0:
            base_ratios.append(base / gross_sum)
    feat["epf_base_ratio_mean"] = _mean(base_ratios)
    feat["epf_base_ratio_min"] = min(base_ratios) if base_ratios else 1.0
    feat["epf_base_ratio_below_50pct_count"] = float(
        sum(1 for r in base_ratios if r < 0.5)
    )

    # blank deductions + duplicates
    feat["blank_deductions_count"] = facts.get(("blank_deductions", "2025-01"), 0.0) + facts.get(
        ("blank_deductions", "2025-02"), 0.0
    ) + facts.get(("blank_deductions", "2025-03"), 0.0)

    # --- document/OCR quality features ---------------------------------------
    feat["doc_type_count"] = float(len(doc_types))
    feat["wage_doc_count"] = float(doc_types.get("wage_register", 0))
    feat["attendance_doc_count"] = float(doc_types.get("attendance_register", 0))
    feat["epf_doc_count"] = float(doc_types.get("epf_statement", 0))
    feat["missing_doc_types"] = float(
        sum(1 for t in ("wage_register", "attendance_register", "epf_statement", "licence")
            if doc_types.get(t, 0) == 0)
    )
    feat["doc_count_total"] = float(len(docs))

    from app.models import DocumentPage

    page_confs = [
        p.ocr_confidence
        for p in db.execute(
            select(DocumentPage).join(Document).where(Document.establishment_id == est.id)
        ).scalars().all()
    ]
    feat["ocr_conf_mean"] = _mean(page_confs)
    feat["ocr_conf_min"] = min(page_confs) if page_confs else 0.0
    feat["ocr_conf_below_80_pct"] = _safe_div(
        float(sum(1 for c in page_confs if c < 0.8)), len(page_confs)
    )

    # declared vs registered employee count
    feat["declared_employee_count"] = float(est.employee_count_declared)
    feat["roster_vs_declared_ratio"] = _safe_div(
        feat["roster_size"], max(est.employee_count_declared, 1)
    )
    feat["is_licence_present"] = 1.0 if doc_types.get("licence") else 0.0

    return feat


FEATURE_NAMES = [
    "roster_size",
    "wage_vs_attendance_roster_ratio",
    "epf_vs_wage_roster_ratio",
    "missing_from_wage_count",
    "missing_from_epf_count",
    "gross_total",
    "gross_period_std",
    "gross_period_trend",
    "net_to_gross_ratio",
    "days_paid_vs_present_total_delta",
    "days_paid_vs_present_ratio",
    "epf_base_to_gross_ratio",
    "epf_contrib_to_base_ratio",
    "epf_base_per_employee",
    "days_present_mean",
    "days_present_std",
    "days_paid_mean",
    "days_paid_std",
    "employee_gross_mean",
    "employee_gross_std",
    "employee_gross_gini",
    "days_violation_count",
    "days_violation_total_delta",
    "days_violation_rate",
    "epf_base_ratio_mean",
    "epf_base_ratio_min",
    "epf_base_ratio_below_50pct_count",
    "blank_deductions_count",
    "doc_type_count",
    "wage_doc_count",
    "attendance_doc_count",
    "epf_doc_count",
    "missing_doc_types",
    "doc_count_total",
    "ocr_conf_mean",
    "ocr_conf_min",
    "ocr_conf_below_80_pct",
    "declared_employee_count",
    "roster_vs_declared_ratio",
    "is_licence_present",
]


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _std(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = _mean(xs)
    return (sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5


def _trend(xs: list[float]) -> float:
    if len(xs) < 2 or sum(xs) == 0:
        return 0.0
    return (xs[-1] - xs[0]) / (sum(xs) / len(xs))


def _gini(xs: list[float]) -> float:
    """Gini coefficient of wage dispersion (0 = equal, 1 = maximal inequality)."""
    if not xs or sum(xs) == 0:
        return 0.0
    xs_sorted = sorted(xs)
    n = len(xs_sorted)
    cum = 0.0
    for i, x in enumerate(xs_sorted, start=1):
        cum += i * x
    return (2 * cum) / (n * sum(xs_sorted)) - (n + 1) / n
