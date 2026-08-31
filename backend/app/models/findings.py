"""Findings, evidence links, risk scores/factors, feedback, audit models."""

from __future__ import annotations

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.common import TimestampMixin, UUIDMixin

# Finding status workflow (human-in-the-loop; AI never finalizes a decision)
FINDING_STATUSES = ["new", "under_review", "verified", "dismissed", "resolved"]
SEVERITIES = ["low", "medium", "high", "critical"]


class Finding(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "finding"

    establishment_id: Mapped[str] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE")
    )
    finding_code: Mapped[str] = mapped_column(String(80))  # stable code, e.g. FD-CROSS-001
    finding_type: Mapped[str] = mapped_column(String(50))  # anomaly type (8 types)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="new", index=True)
    severity: Mapped[str] = mapped_column(String(20), default="medium", index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.9)
    risk_contribution: Mapped[float] = mapped_column(Float, default=0.0)
    detector: Mapped[str] = mapped_column(String(80), default="")  # which detector emitted it
    rule_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    requirement_id: Mapped[str | None] = mapped_column(
        ForeignKey("compliance_requirement.id", ondelete="SET NULL"), nullable=True
    )
    recommended_verification: Mapped[str] = mapped_column(Text, default="")
    suggested_action: Mapped[str] = mapped_column(Text, default="")
    rule_version: Mapped[str] = mapped_column(String(30), default="rules-v1")
    processing_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    detail_json: Mapped[dict] = mapped_column(JSON, default=dict)  # detector specifics
    recurrence_count: Mapped[int] = mapped_column(Integer, default=1)
    source_ground_truth: Mapped[str] = mapped_column(String(50), default="system")  # provenance
    resolved_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resolved_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)

    establishment = relationship("Establishment", back_populates="findings")
    requirement = relationship("ComplianceRequirement", back_populates="findings")
    evidence_links: Mapped[list[FindingEvidence]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )
    feedback: Mapped[list[InspectorFeedback]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Finding {self.finding_code} {self.severity}>"


class FindingEvidence(UUIDMixin, TimestampMixin, Base):
    """Join object: finding <-> evidence (with the reason this evidence is attached)."""

    __tablename__ = "finding_evidence"

    finding_id: Mapped[str] = mapped_column(ForeignKey("finding.id", ondelete="CASCADE"))
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(String(300), default="")

    finding = relationship("Finding", back_populates="evidence_links")
    evidence = relationship("Evidence", back_populates="findings")


class RiskScore(UUIDMixin, TimestampMixin, Base):
    """One scored pass over an establishment (versioned, decomposable)."""

    __tablename__ = "risk_score"

    establishment_id: Mapped[str] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE")
    )
    score: Mapped[float] = mapped_column(Float, default=0.0)  # 0..100
    priority: Mapped[str] = mapped_column(String(20), default="LOW")  # LOW/MEDIUM/HIGH/CRITICAL
    score_version: Mapped[str] = mapped_column(String(30), default="risk-v1")
    model_name: Mapped[str] = mapped_column(String(80), default="deterministic-weighted")
    finding_count: Mapped[int] = mapped_column(Integer, default=0)
    explanation: Mapped[str] = mapped_column(Text, default="")  # human-readable summary
    recommended_next_step: Mapped[str] = mapped_column(Text, default="")
    is_current: Mapped[bool] = mapped_column(default=False)

    establishment = relationship("Establishment", back_populates="risk_scores")
    factors: Mapped[list[RiskFactor]] = relationship(
        back_populates="risk_score", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<RiskScore {self.score:.0f} {self.priority}>"


class RiskFactor(UUIDMixin, TimestampMixin, Base):
    """One decomposition component of a risk score - every point is traceable."""

    __tablename__ = "risk_factor"

    risk_score_id: Mapped[str] = mapped_column(ForeignKey("risk_score.id", ondelete="CASCADE"))
    factor_key: Mapped[str] = mapped_column(String(60))  # e.g. cross_doc_mismatch
    label: Mapped[str] = mapped_column(String(200))
    points: Mapped[float] = mapped_column(Float, default=0.0)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    raw_value: Mapped[float] = mapped_column(Float, default=0.0)
    finding_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    evidence_ids_json: Mapped[list] = mapped_column(JSON, default=list)

    risk_score = relationship("RiskScore", back_populates="factors")


class InspectorFeedback(UUIDMixin, TimestampMixin, Base):
    """Human verification outcome on a finding (the human-in-the-loop record)."""

    __tablename__ = "inspector_feedback"

    finding_id: Mapped[str] = mapped_column(ForeignKey("finding.id", ondelete="CASCADE"))
    reviewer: Mapped[str] = mapped_column(String(100))
    decision: Mapped[str] = mapped_column(String(30))  # verified|dismissed|resolved|note
    note: Mapped[str] = mapped_column(Text, default="")
    is_accurate: Mapped[bool | None] = mapped_column(default=None)  # was AI flag correct?

    finding = relationship("Finding", back_populates="feedback")


class AuditLog(UUIDMixin, TimestampMixin, Base):
    """Hash-chained, tamper-evident audit trail.

    Each entry stores prev_hash and hash = sha256(prev_hash|actor|action|...),
    so any silent modification breaks the chain and is detectable. `seq` is a
    monotonically increasing chain position (timestamps can tie and uuid ids
    are not ordered, so the chain needs an explicit stable order).
    """

    __tablename__ = "audit_log"

    seq: Mapped[int] = mapped_column(Integer, default=0, index=True)
    actor: Mapped[str] = mapped_column(String(100), default="system")
    actor_role: Mapped[str] = mapped_column(String(30), default="system")
    action: Mapped[str] = mapped_column(String(80))
    resource_type: Mapped[str] = mapped_column(String(50), default="")
    resource_id: Mapped[str] = mapped_column(String(100), default="")
    status: Mapped[str] = mapped_column(String(20), default="success")
    request_id: Mapped[str] = mapped_column(String(40), default="-")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    hash: Mapped[str] = mapped_column(String(64), default="", index=True)

    @classmethod
    def compute_hash(
        cls,
        prev_hash: str,
        seq: int,
        actor: str,
        action: str,
        resource_type: str,
        resource_id: str,
        status: str,
        request_id: str,
        metadata_json: str,
    ) -> str:
        """Chain hash over seq + content.

        Deliberately excludes created_at: SQLite returns naive datetimes while
        the in-memory object is tz-aware, so timestamp round-trips differ by
        dialect and would break verification. The explicit monotonic `seq`
        covers ordering; tamper detection needs content, not wall-clock.
        """
        import hashlib

        payload = "|".join(
            [str(seq), prev_hash, actor, action, resource_type, resource_id,
             status, request_id, metadata_json]
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
