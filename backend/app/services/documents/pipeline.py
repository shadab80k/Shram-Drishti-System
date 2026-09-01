"""Document ingest + processing pipeline (versioned, evidence-producing).

Flow per document:
  upload bytes -> sha256 -> immutable storage -> Document row
  -> pages (images registered)
  -> OCR (mock provider reads GT sidecar, applies noise per tier)
  -> classification (deterministic keyword scoring)
  -> extraction (pipe-delimited table rows -> fields/cells with bboxes)
  -> Evidence rows (one per extracted cell/line, traceable to page + bbox)

Every result is attached to a ProcessingRun (versioned); evidence rows are
never overwritten - a re-run creates a new run and new evidence.
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.providers.mock import MockOCRProvider
from app.core.providers.registry import get_classifier_provider
from app.models import (
    Document,
    DocumentPage,
    Establishment,
    Evidence,
    ExtractedField,
    ExtractedTable,
    ProcessingRun,
)
from app.services.storage import get_storage

logger = get_logger("app.pipeline")

PIPELINE_VERSION = "pipeline-v1"

TABLE_COLUMNS = {
    "wage_register": ["EMP_ID", "NAME", "DAYS_PAID", "GROSS", "DEDUCTIONS", "NET"],
    "attendance_register": ["EMP_ID", "NAME", "MONTH", "DAYS_PRESENT"],
    "epf_statement": ["EMP_ID", "NAME", "WAGE_BASE", "EPF_CONTRIB"],
    "licence": ["FIELD", "VALUE"],
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ingest_document(
    db: Session,
    establishment_id: str,
    filename: str,
    data: bytes,
    doc_type_hint: str | None = None,
    period: str = "",
    mime_type: str = "image/png",
    page_descriptors: list[dict] | None = None,
) -> Document:
    """Register an immutable original + page artifacts, return the Document."""
    storage = get_storage()
    doc_id_key = hashlib.sha1(
        (establishment_id + filename + sha256_bytes(data)).encode()
    ).hexdigest()[:16]
    original_key = f"documents/{doc_id_key}/original_{Path(filename).name}"
    storage.put(original_key, data)

    doc = Document(
        establishment_id=establishment_id,
        doc_type=doc_type_hint or "unknown",
        title=Path(filename).stem,
        storage_key=original_key,
        sha256=sha256_bytes(data),
        size_bytes=len(data),
        mime_type=mime_type,
        period=period,
        status="pending",
    )
    db.add(doc)
    db.flush()

    # Register pages from descriptors (corpus flow) or as single-page (upload flow)
    descriptors = page_descriptors or [
        {"image_key": None, "page_number": 1, "noise_pct": 0}
    ]
    for pd in descriptors:
        image_key = pd.get("image_key")
        if image_key:
            # corpus page: already an immutable object in storage (with its
            # .gt.json sidecar next to it for the mock OCR provider)
            key = image_key
        else:
            key = f"documents/{doc.id}/pages/page_1.png"
            storage.put(key, data)
        page = DocumentPage(
            document_id=doc.id,
            page_number=pd.get("page_number", 1),
            image_key=key,
        )
        db.add(page)
    db.flush()
    return doc


def _parse_row(line_text: str, columns: list[str]) -> list[str] | None:
    parts = line_text.split("|")
    if len(parts) != len(columns):
        return None
    return [p.strip() for p in parts]


def _cell_bbox(row_bbox: list[int], col_idx: int, n_cols: int) -> list[int]:
    x0, y0, x1, y1 = row_bbox
    w = (x1 - x0) / n_cols
    return [int(x0 + w * col_idx), y0, int(x0 + w * (col_idx + 1)), y1]


def process_document(
    db: Session,
    document: Document,
    pages: list[DocumentPage],
    noise_pct: int = 0,
) -> ProcessingRun:
    """Run OCR -> classify -> extract for one document; persist evidence."""
    started = time.perf_counter()
    ocr = MockOCRProvider()
    classifier = get_classifier_provider()

    run = ProcessingRun(
        document_id=document.id,
        run_version=PIPELINE_VERSION,
        ocr_provider=ocr.name,
        classifier_provider=classifier.name,
        status="ok",
    )
    db.add(run)
    db.flush()

    all_text_parts: list[str] = []
    line_conf_by_page: dict[int, dict[str, float]] = {}
    line_bbox_by_page: dict[int, dict[str, tuple[int, int, int, int]]] = {}
    for page in sorted(pages, key=lambda p: p.page_number):
        result = ocr.run_from_key(page.image_key, page.page_number, noise_pct=noise_pct)
        page.ocr_text = result.text
        confidences = [ln.confidence for ln in result.lines]
        page.ocr_confidence = (
            round(sum(confidences) / len(confidences), 3) if confidences else 0.0
        )
        line_conf_by_page[page.page_number] = {ln.text: ln.confidence for ln in result.lines}
        # A-1: keep row geometry so table-cell evidence can cite the exact
        # region on the page it was extracted from
        line_bbox_by_page[page.page_number] = {
            ln.text: (ln.bbox[0], ln.bbox[1], ln.bbox[2], ln.bbox[3])
            for ln in result.lines
            if ln.bbox
        }
        all_text_parts.append(result.text)

        for ln in result.lines:
            if ln.bbox:
                db.add(
                    Evidence(
                        document_id=document.id,
                        page_number=page.page_number,
                        kind="ocr_line",
                        label=ln.text[:80],
                        extracted_text=ln.text,
                        bbox_json=list(ln.bbox),
                        confidence=ln.confidence,
                        document_sha256=document.sha256,
                        processing_run_id=run.id,
                    )
                )

    full_text = "\n".join(all_text_parts)
    classification = classifier.classify(full_text)
    needs_classification = document.doc_type in ("unknown", None) or classification.confidence >= 0.85
    if needs_classification and classification.doc_type != "unknown":
        document.doc_type = classification.doc_type
    run.classification_doc_type = classification.doc_type
    run.classification_confidence = classification.confidence

    # structured extraction on table lines
    columns = TABLE_COLUMNS.get(document.doc_type, [])
    field_count = 0
    table_count = 0
    evidence_count = 0
    for page in sorted(pages, key=lambda p: p.page_number):
        if not columns:
            continue
        rows_json: list[dict] = []
        table = ExtractedTable(
            document_id=document.id,
            processing_run_id=run.id,
            name=document.doc_type,
            page_number=page.page_number,
            columns_json=columns,
        )
        db.add(table)
        db.flush()
        table_count += 1

        for line_text in page.ocr_text.split("\n"):
            cells = _parse_row(line_text, columns)
            if cells is None or not any(c for c in cells):
                continue
            if cells[0].strip().upper() == columns[0].strip().upper():
                continue  # header row rendered as data line
            row_conf = line_conf_by_page.get(page.page_number, {}).get(line_text, page.ocr_confidence)
            # A-1: source row bbox (from OCR/GT) split into per-column cell
            # regions, so each table-cell evidence row stays traceable to the
            # exact page region it came from
            row_bbox = line_bbox_by_page.get(page.page_number, {}).get(line_text)
            n_cols = len(columns)
            row_dict: dict = {}
            for col_idx, (col, value) in enumerate(zip(columns, cells, strict=True)):
                bbox = _cell_bbox(list(row_bbox), col_idx, n_cols) if row_bbox else None
                ev = Evidence(
                    document_id=document.id,
                    page_number=page.page_number,
                    kind="table_cell",
                    label=f"{col}={value}"[:80],
                    extracted_text=value,
                    bbox_json=bbox,
                    confidence=row_conf,
                    document_sha256=document.sha256,
                    processing_run_id=run.id,
                )
                db.add(ev)
                db.flush()
                evidence_count += 1
                db.add(
                    ExtractedField(
                        document_id=document.id,
                        processing_run_id=run.id,
                        page_number=page.page_number,
                        name=f"{document.doc_type}.{col}",
                        value=value,
                        bbox_json=bbox,
                        confidence=row_conf,
                    )
                )
                field_count += 1
                row_dict[col] = {"value": value, "evidence_id": ev.id, "confidence": row_conf}
            rows_json.append(row_dict)
        table.rows_json = rows_json

    run.field_count = field_count
    run.table_count = table_count
    run.evidence_count = evidence_count
    run.duration_ms = int((time.perf_counter() - started) * 1000)
    run.stats = {
        "pages": len(pages),
        "classification": classification.doc_type,
        "classification_confidence": classification.confidence,
    }
    document.status = "processed"
    db.flush()
    logger.info(
        "pipeline.document_processed",
        document_id=document.id,
        doc_type=document.doc_type,
        fields=field_count,
        evidence=evidence_count,
        duration_ms=run.duration_ms,
    )
    return run


def ingest_corpus_document(
    db: Session,
    establishment: Establishment,
    descriptor: dict,
) -> Document:
    """Ingest one generated corpus page-group as a document (original = first page PNG)."""
    storage = get_storage()
    image_key = descriptor["image_key"]
    data = storage.get(image_key)
    doc = ingest_document(
        db=db,
        establishment_id=establishment.id,
        filename=Path(image_key).name,
        data=data,
        doc_type_hint=descriptor.get("doc_type", "unknown"),
        period=descriptor.get("period", ""),
        page_descriptors=[descriptor],
    )
    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == doc.id)
        .order_by(DocumentPage.page_number)
        .all()
    )
    process_document(db, doc, pages, noise_pct=descriptor.get("noise_pct", 0))
    return doc
