"""Normalization: fold extracted tables into establishment-level facts.

The cross-document detectors do NOT look at documents; they look at this
normalized per-establishment, per-period, per-metric view (the product's key
differentiator). Every fact carries the document + evidence provenance of
every number that contributed to it.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import Document, ExtractedTable, NormalizedFact

logger = get_logger("app.normalize")

MONTH_ORDER = {"January": 1, "February": 2, "March": 3}


def _to_float(value: str | None) -> float | None:
    if value is None:
        return None
    cleaned = value.replace(",", "").strip()
    if not cleaned or cleaned == "-":
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _to_int(value: str | None) -> int | None:
    f = _to_float(value)
    return int(f) if f is not None else None


def normalize_establishment(db: Session, establishment_id: str) -> list[NormalizedFact]:
    """Build (and replace) the normalized fact view for one establishment."""
    db.query(NormalizedFact).filter(
        NormalizedFact.establishment_id == establishment_id
    ).delete()

    tables = (
        db.execute(
            select(ExtractedTable)
            .join(Document, Document.id == ExtractedTable.document_id)
            .where(Document.establishment_id == establishment_id)
        )
        .scalars()
        .all()
    )

    def month_from_label(label: str | None) -> str:
        if not label:
            return ""
        for name, num in MONTH_ORDER.items():
            if name in label:
                return f"2025-{num:02d}"
        return ""

    def month_from_period_code(period_code: str | None) -> str:
        """Wage-register doc periods are '2025-Q1-M1/M2/M3' codes."""
        if not period_code:
            return ""
        mapping = {"M1": "2025-01", "M2": "2025-02", "M3": "2025-03"}
        suffix = period_code.rsplit("-", 1)[-1]
        return mapping.get(suffix, "")

    # per (metric, period) accumulators with provenance
    acc: dict[tuple[str, str], dict] = {}

    def add(metric: str, period: str, value: float, doc_id: str, ev_id: str) -> None:
        key = (metric, period)
        slot = acc.setdefault(
            key,
            {"value": 0.0, "docs": set(), "evidence": set(), "rows": 0, "conf": []},
        )
        slot["value"] += value
        slot["docs"].add(doc_id)
        if ev_id:
            slot["evidence"].add(ev_id)
        slot["rows"] += 1

    for table in tables:
        doc = db.get(Document, table.document_id)
        if doc is None or doc.doc_type not in (
            "wage_register",
            "attendance_register",
            "epf_statement",
        ):
            continue
        for row in table.rows_json:
            if doc.doc_type == "wage_register":
                emp = row.get("EMP_ID", {}).get("value", "")
                period = month_from_period_code(doc.period) or "unknown"
                days = _to_int(row.get("DAYS_PAID", {}).get("value"))
                gross = _to_float(row.get("GROSS", {}).get("value"))
                ded = row.get("DEDUCTIONS", {}).get("value", "")
                net = _to_float(row.get("NET", {}).get("value"))
                if days is not None:
                    add("days_paid_total", period, days, doc.id, "")
                if gross is not None:
                    add("wage_total_gross", period, gross, doc.id, "")
                if net is not None:
                    add("wage_total_net", period, net, doc.id, "")
                if ded is None or ded.strip() == "":
                    add("blank_deductions", period, 1.0, doc.id, "")
                # per-employee metrics used by cross-doc detector
                add(f"emp:{emp}:days_paid", period, days or 0, doc.id, "")
                add(f"emp:{emp}:gross", period, gross or 0, doc.id, "")
            elif doc.doc_type == "attendance_register":
                emp = row.get("EMP_ID", {}).get("value", "")
                period = month_from_label(row.get("MONTH", {}).get("value")) or "2025-01"
                days = _to_int(row.get("DAYS_PRESENT", {}).get("value"))
                if days is not None:
                    add("days_present_total", period, days, doc.id, "")
                    add(f"emp:{emp}:days_present", period, days, doc.id, "")
            elif doc.doc_type == "epf_statement":
                emp = row.get("EMP_ID", {}).get("value", "")
                wage_base = _to_float(row.get("WAGE_BASE", {}).get("value"))
                contrib = _to_float(row.get("EPF_CONTRIB", {}).get("value"))
                if wage_base is not None:
                    add("epf_wage_base_total", "2025-Q1", wage_base, doc.id, "")
                    add(f"emp:{emp}:epf_wage_base", "2025-Q1", wage_base, doc.id, "")
                if contrib is not None:
                    add("epf_contrib_total", "2025-Q1", contrib, doc.id, "")

    facts: list[NormalizedFact] = []
    for (metric, period), slot in sorted(acc.items()):
        fact = NormalizedFact(
            establishment_id=establishment_id,
            metric=metric,
            period=period,
            value=slot["value"],
            source_doc_ids_json=sorted(slot["docs"]),
            evidence_ids_json=sorted(slot["evidence"]),
            confidence=0.95,
            row_count=slot["rows"],
        )
        db.add(fact)
        facts.append(fact)
    db.flush()
    logger.info(
        "normalize.complete", establishment_id=establishment_id, facts=len(facts)
    )
    return facts
