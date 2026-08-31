"""Document, page, processing-run and extraction models (evidence backbone)."""

from __future__ import annotations

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.common import TimestampMixin, UUIDMixin


class Document(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "document"

    establishment_id: Mapped[str] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE")
    )
    doc_type: Mapped[str] = mapped_column(String(50), default="unknown")
    title: Mapped[str] = mapped_column(String(200), default="-")
    storage_key: Mapped[str] = mapped_column(String(300))  # original immutable object
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    mime_type: Mapped[str] = mapped_column(String(100), default="image/png")
    period: Mapped[str] = mapped_column(String(20), default="")  # e.g. 2025-Q1
    status: Mapped[str] = mapped_column(String(30), default="pending")  # pending|processed|failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    establishment = relationship("Establishment", back_populates="documents")
    pages: Mapped[list[DocumentPage]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    fields: Mapped[list[ExtractedField]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    tables: Mapped[list[ExtractedTable]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    runs: Mapped[list[ProcessingRun]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Document {self.doc_type} {self.status}>"


class DocumentPage(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "document_page"

    document_id: Mapped[str] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    page_number: Mapped[int] = mapped_column(Integer)
    image_key: Mapped[str] = mapped_column(String(300))  # page render (immutable)
    width: Mapped[int] = mapped_column(Integer, default=1240)
    height: Mapped[int] = mapped_column(Integer, default=1754)
    ocr_text: Mapped[str] = mapped_column(Text, default="")
    ocr_confidence: Mapped[float] = mapped_column(Float, default=0.0)

    document = relationship("Document", back_populates="pages")


class ProcessingRun(UUIDMixin, TimestampMixin, Base):
    """A versioned processing pass over a document.

    Evidence/extraction rows created by a run carry its id, so a future improved
    OCR/extraction version can be compared against the old one without
    overwriting anything.
    """

    __tablename__ = "processing_run"

    document_id: Mapped[str] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    run_version: Mapped[int] = mapped_column(String(30), default="pipeline-v1")
    ocr_provider: Mapped[str] = mapped_column(String(50), default="mock-ocr")
    classifier_provider: Mapped[str] = mapped_column(String(50), default="mock-classifier")
    extraction_provider: Mapped[str] = mapped_column(String(50), default="mock-extractor")
    classification_doc_type: Mapped[str] = mapped_column(String(50), default="unknown")
    classification_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    field_count: Mapped[int] = mapped_column(Integer, default=0)
    table_count: Mapped[int] = mapped_column(Integer, default=0)
    evidence_count: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="ok")
    stats: Mapped[dict] = mapped_column(JSON, default=dict)

    document = relationship("Document", back_populates="runs")


class ExtractedField(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "extracted_field"

    document_id: Mapped[str] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    processing_run_id: Mapped[str] = mapped_column(
        ForeignKey("processing_run.id", ondelete="CASCADE")
    )
    page_number: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(100))  # e.g. establishment_name
    value: Mapped[str] = mapped_column(Text, default="")
    bbox_json: Mapped[str | None] = mapped_column(JSON, nullable=True)  # [x0,y0,x1,y1]
    confidence: Mapped[float] = mapped_column(Float, default=1.0)

    document = relationship("Document", back_populates="fields")


class ExtractedTable(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "extracted_table"

    document_id: Mapped[str] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    processing_run_id: Mapped[str] = mapped_column(
        ForeignKey("processing_run.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(100), default="main")
    page_number: Mapped[int] = mapped_column(Integer, default=1)
    columns_json: Mapped[list] = mapped_column(JSON, default=list)
    rows_json: Mapped[list] = mapped_column(JSON, default=list)  # [{col: {value,bbox,conf}}]

    document = relationship("Document", back_populates="tables")


class Evidence(UUIDMixin, TimestampMixin, Base):
    """First-class evidence object: where a fact came from, exactly."""

    __tablename__ = "evidence"

    document_id: Mapped[str] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    page_number: Mapped[int] = mapped_column(Integer, default=1)
    kind: Mapped[str] = mapped_column(String(30), default="field")  # field|table_cell|ocr_line
    label: Mapped[str] = mapped_column(String(200), default="")
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    bbox_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    document_sha256: Mapped[str] = mapped_column(String(64), default="")
    processing_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("processing_run.id", ondelete="SET NULL"), nullable=True
    )

    findings: Mapped[list[FindingEvidence]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan"
    )


from app.models.findings import FindingEvidence  # noqa: E402
