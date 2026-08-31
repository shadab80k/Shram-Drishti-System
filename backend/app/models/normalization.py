"""NormalizedFact: the cross-document layer.

Instead of analysing documents in isolation, extraction results are folded
into establishment-level normalized facts (per period, per metric) which the
cross-document detectors consume. This is the product's key differentiator.
"""

from __future__ import annotations

from sqlalchemy import JSON, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import TimestampMixin, UUIDMixin


class NormalizedFact(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "normalized_fact"

    establishment_id: Mapped[str] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"), index=True
    )
    metric: Mapped[str] = mapped_column(String(80), index=True)
    # metric vocabulary:
    #   employee_count_attendance | employee_count_wage | employee_count_epf
    #   wage_total_gross | wage_total_net | epf_employee_contrib | epf_employer_contrib
    #   epf_wage_base_total | days_present_total | overtime_hours_total
    period: Mapped[str] = mapped_column(String(20), index=True)  # e.g. 2025-Q1
    value: Mapped[float] = mapped_column(Float, default=0.0)
    source_doc_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    evidence_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
