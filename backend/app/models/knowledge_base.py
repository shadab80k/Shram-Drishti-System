"""Knowledge base: synthetic labour-code sources, requirements, rules."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.common import TimestampMixin, UUIDMixin


class LabourCodeSource(UUIDMixin, TimestampMixin, Base):
    """A (synthetic) legal source: labour code / chapter / notification."""

    __tablename__ = "labour_code_source"

    code: Mapped[str] = mapped_column(String(50), unique=True)  # e.g. SRC-OC-001
    title: Mapped[str] = mapped_column(String(300))
    source_type: Mapped[str] = mapped_column(String(50), default="labour_code")
    version: Mapped[str] = mapped_column(String(30), default="synthetic-kb-v1")
    effective_date: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    citation: Mapped[str] = mapped_column(String(300), default="")
    approval_status: Mapped[str] = mapped_column(String(20), default="pending")
    approved_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str] = mapped_column(String(100), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    disclaimer: Mapped[str] = mapped_column(
        String(300),
        default="Synthetic Demo KB v1.0 - illustrative only, not legal advice.",
    )

    requirements: Mapped[list[ComplianceRequirement]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class ComplianceRequirement(UUIDMixin, TimestampMixin, Base):
    """An approved requirement with applicability + evidence expectations."""

    __tablename__ = "compliance_requirement"

    source_id: Mapped[str] = mapped_column(
        ForeignKey("labour_code_source.id", ondelete="CASCADE")
    )
    requirement_code: Mapped[str] = mapped_column(String(50), unique=True)  # REQ-OC-WR-01
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    applies_to_doc_types: Mapped[list] = mapped_column(JSON, default=list)  # ["wage_register"]
    expected_fields: Mapped[list] = mapped_column(JSON, default=list)  # ["gross_wage","net_wage"]
    evidence_expectation: Mapped[str] = mapped_column(Text, default="")
    severity_hint: Mapped[str] = mapped_column(String(20), default="medium")
    approval_status: Mapped[str] = mapped_column(String(20), default="pending")

    source = relationship("LabourCodeSource", back_populates="requirements")
    rules: Mapped[list[ComplianceRule]] = relationship(
        back_populates="requirement", cascade="all, delete-orphan"
    )
    findings: Mapped[list[Finding]] = relationship(
        back_populates="requirement"
    )

if TYPE_CHECKING:
    from app.models.findings import Finding


class ComplianceRule(UUIDMixin, TimestampMixin, Base):
    """Declarative, versioned, deterministic rule (never an LLM prompt)."""

    __tablename__ = "compliance_rule"

    requirement_id: Mapped[str] = mapped_column(
        ForeignKey("compliance_requirement.id", ondelete="CASCADE")
    )
    rule_code: Mapped[str] = mapped_column(String(50), unique=True)  # RULE-CROSS-001
    rule_type: Mapped[str] = mapped_column(String(50))  # presence|cross_doc|numeric|date|...
    description: Mapped[str] = mapped_column(Text, default="")
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)  # typed params
    severity: Mapped[str] = mapped_column(String(20), default="medium")
    version: Mapped[str] = mapped_column(String(30), default="rules-v1")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    requirement = relationship("ComplianceRequirement", back_populates="rules")


class KnowledgeBaseVersion(UUIDMixin, TimestampMixin, Base):
    """Audit of KB releases: what was approved, by whom, when."""

    __tablename__ = "knowledge_base_version"

    kb_version: Mapped[str] = mapped_column(String(30), unique=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    source_count: Mapped[int] = mapped_column(Integer, default=0)
    requirement_count: Mapped[int] = mapped_column(Integer, default=0)
    rule_count: Mapped[int] = mapped_column(Integer, default=0)
    published_by: Mapped[str] = mapped_column(String(100), default="")
