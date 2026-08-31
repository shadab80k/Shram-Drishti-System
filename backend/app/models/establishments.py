"""Establishment and case domain models."""

from __future__ import annotations

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.common import TimestampMixin, UUIDMixin


class Establishment(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "establishment"

    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(50), unique=True)
    sector: Mapped[str] = mapped_column(String(100), default="textiles")
    district: Mapped[str] = mapped_column(String(100), default="-")
    state: Mapped[str] = mapped_column(String(100), default="-")
    employee_count_declared: Mapped[int] = mapped_column(Integer, default=0)
    registration_number: Mapped[str] = mapped_column(String(100), default="-")
    # Synthetic corpus ground truth (demo only; production would not store this)
    ground_truth_tier: Mapped[str] = mapped_column(String(50), default="unknown")
    ground_truth_high_risk: Mapped[bool] = mapped_column(Boolean, default=False)

    documents: Mapped[list[Document]] = relationship(
        back_populates="establishment", cascade="all, delete-orphan"
    )
    findings: Mapped[list[Finding]] = relationship(
        back_populates="establishment", cascade="all, delete-orphan"
    )
    risk_scores: Mapped[list[RiskScore]] = relationship(
        back_populates="establishment", cascade="all, delete-orphan"
    )
    cases: Mapped[list[Case]] = relationship(
        back_populates="establishment", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Establishment {self.code}>"


class Case(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "case"

    establishment_id: Mapped[str] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(30), default="open")
    assigned_to: Mapped[str | None] = mapped_column(String(100), nullable=True)
    period_from: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_to: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)

    establishment: Mapped[Establishment] = relationship(back_populates="cases")
    notes: Mapped[list[CaseNote]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )


class CaseNote(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "case_note"

    case_id: Mapped[str] = mapped_column(ForeignKey("case.id", ondelete="CASCADE"))
    author: Mapped[str] = mapped_column(String(100))
    note: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(30), default="note")  # note | decision | system

    case: Mapped[Case] = relationship(back_populates="notes")


from app.models.documents import Document  # noqa: E402
from app.models.findings import Finding, RiskScore  # noqa: E402
