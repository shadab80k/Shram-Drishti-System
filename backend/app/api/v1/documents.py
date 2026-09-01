"""Documents + Evidence API: browse, upload, page image serving, evidence detail."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.core.logging import get_logger, get_request_id
from app.core.masking import mask_text
from app.db.session import get_db
from app.models import Document, DocumentPage, Establishment, Evidence, ExtractedTable
from app.security import User, require_permission
from app.services.audit.service import record_event
from app.services.documents.pipeline import (
    TABLE_COLUMNS,
    ingest_document,
    process_document,
    sha256_bytes,
)
from app.services.storage import get_storage

router = APIRouter(tags=["documents"])
logger = get_logger("app.api.documents")

# S-8: PII-shaped tokens are masked in API responses at the presentation
# boundary. Raw evidence in the DB stays byte-identical for provenance; only
# this display layer applies masking. A masked response is annotated so
# consumers never mistake it for the stored original.
_MASKED_NOTE = "PII-shaped values are masked at the API boundary; stored evidence remains raw and immutable."

# Content signatures (magic bytes) for the upload allowlist - the declared
# Content-Type header is never trusted on its own (audit B-1).
_UPLOAD_SIGNATURES: list[tuple[bytes, str]] = [
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"%PDF-", "application/pdf"),
]


def _detect_mime(data: bytes) -> str | None:
    """Return the detected MIME type from magic bytes, or None if unknown."""
    for signature, mime in _UPLOAD_SIGNATURES:
        if data.startswith(signature):
            return mime
    return None


@router.get("/documents")
def list_documents(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("documents.read")),
    establishment_id: str | None = Query(None),
    doc_type: str | None = Query(None),
    limit: int = Query(200, le=1000),
) -> dict:
    filters = []
    if establishment_id:
        filters.append(Document.establishment_id == establishment_id)
    if doc_type:
        filters.append(Document.doc_type == doc_type)
    stmt = select(Document).order_by(Document.created_at.desc()).limit(limit)
    if filters:
        stmt = select(Document).where(*filters).order_by(Document.created_at.desc()).limit(limit)
    docs = list(db.execute(stmt).scalars().all())
    return {
        "items": [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "title": d.title,
                "period": d.period,
                "status": d.status,
                "sha256": d.sha256,
                "size_bytes": d.size_bytes,
                "establishment_id": d.establishment_id,
            }
            for d in docs
        ],
        "count": len(docs),
    }


@router.post("/documents/upload", status_code=201, response_model=None)
async def upload_document(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("documents.upload")),
    file: UploadFile = File(..., description="PNG, JPEG or PDF register page"),
    establishment_id: str = Form(..., description="Existing establishment ID"),
    doc_type: str = Form("unknown", description="Hint: wage_register / attendance_register / epf_statement / licence / unknown"),
    period: str = Form("", description="e.g. 2025-Q1-M1"),
) -> Response | dict:
    """Upload one document page (multipart), ingest immutably and process.

    Reuses the same ingest/process pipeline as the corpus flow - no duplicated
    logic (audit B-1). Size + MIME are enforced from actual bytes (magic
    numbers), not from client-declared headers.
    """
    settings = get_settings()
    data = await file.read()

    if not data:
        raise AppError(
            code="upload_empty",
            message="Uploaded file is empty.",
            status_code=422,
        )
    if len(data) > settings.max_upload_bytes:
        raise AppError(
            code="upload_too_large",
            message=(
                f"Uploaded file exceeds the {settings.max_upload_mb} MB limit."
            ),
            status_code=413,
            details={"size_bytes": len(data), "limit_bytes": settings.max_upload_bytes},
        )

    detected = _detect_mime(data)
    if detected is None or detected not in settings.upload_allowed_mime_list:
        raise AppError(
            code="unsupported_media_type",
            message=(
                f"Unsupported file type. Allowed: {', '.join(settings.upload_allowed_mime_list)}."
            ),
            status_code=415,
            details={"detected": detected},
        )

    if doc_type not in ("unknown", *TABLE_COLUMNS.keys()):
        raise AppError(
            code="validation_error",
            message=f"Unknown document type '{doc_type}'. Allowed: unknown, "
            f"{', '.join(TABLE_COLUMNS.keys())}.",
            status_code=422,
        )

    est = db.get(Establishment, establishment_id)
    if est is None:
        raise NotFoundError("Establishment", establishment_id)

    filename = Path(file.filename or "upload").name
    if ":" in filename:
        # Storage keys must stay portable: a colon parses as a drive letter
        # on Windows and as an ADS stream on NTFS, so the storage resolver
        # rejects it on every platform. Reject here (422) rather than let
        # ingest blow up as a 500 later.
        raise AppError(
            code="validation_error",
            message="Filename must not contain ':' (rejected for portability "
            "of the storage key).",
            status_code=422,
        )
    sha256 = sha256_bytes(data)

    # idempotent re-upload: identical bytes for the same establishment return
    # the already-ingested immutable document instead of a duplicate row
    existing = db.execute(
        select(Document).where(
            Document.establishment_id == establishment_id,
            Document.sha256 == sha256,
        ).limit(1)
    ).scalars().first()
    if existing is not None:
        record_event(
            db,
            actor=user.username,
            actor_role=user.role.value,
            action="document.upload_duplicate",
            resource_type="document",
            resource_id=existing.id,
            status="duplicate",
            request_id=get_request_id(),
            metadata={"establishment": est.code, "sha256": sha256, "filename": filename[:120]},
        )
        db.commit()
        return JSONResponse(
            status_code=200,
            content={
                "id": existing.id,
                "establishment_id": existing.establishment_id,
                "doc_type": existing.doc_type,
                "title": existing.title,
                "period": existing.period,
                "sha256": existing.sha256,
                "size_bytes": existing.size_bytes,
                "storage_key": existing.storage_key,
                "status": existing.status,
                "duplicate": True,
                "note": "Identical file already on record (same SHA-256); original returned.",
            },
        )

    document = ingest_document(
        db=db,
        establishment_id=establishment_id,
        filename=filename,
        data=data,
        doc_type_hint=doc_type,
        period=period,
        mime_type=detected,
    )
    db.flush()
    pages = list(
        db.execute(
            select(DocumentPage)
            .where(DocumentPage.document_id == document.id)
            .order_by(DocumentPage.page_number)
        ).scalars().all()
    )
    run = process_document(db, document, pages)
    record_event(
        db,
        actor=user.username,
        actor_role=user.role.value,
        action="document.uploaded",
        resource_type="document",
        resource_id=document.id,
        status="success",
        request_id=get_request_id(),
        metadata={
            "establishment": est.code,
            "filename": filename[:120],
            "doc_type": document.doc_type,
            "sha256": document.sha256,
            "size_bytes": document.size_bytes,
            "processing_run": run.run_version,
        },
    )
    db.commit()
    logger.info(
        "document.uploaded",
        document_id=document.id,
        establishment=est.code,
        sha256=document.sha256,
        by=user.username,
    )
    return {
        "id": document.id,
        "establishment_id": document.establishment_id,
        "doc_type": document.doc_type,
        "title": document.title,
        "period": document.period,
        "sha256": document.sha256,
        "size_bytes": document.size_bytes,
        "storage_key": document.storage_key,
        "status": document.status,
        "processing_run": {
            "id": run.id,
            "version": run.run_version,
            "status": run.status,
            "evidence_rows": run.evidence_count,
            "field_count": run.field_count,
        },
        "note": (
            "Original stored immutably (SHA-256 addressed). Processing used the "
            "deterministic mock OCR provider; real documents require a real "
            "OCR adapter (see docs/GOVT_ADOPTION_ROADMAP.md)."
        ),
    }


@router.get("/documents/{document_id}")
def get_document(
    document_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("documents.read")),
) -> dict:
    doc = db.get(Document, document_id)
    if doc is None:
        raise NotFoundError("Document", document_id)
    pages = list(
        db.execute(
            select(DocumentPage)
            .where(DocumentPage.document_id == doc.id)
            .order_by(DocumentPage.page_number)
        ).scalars().all()
    )
    tables = list(
        db.execute(select(ExtractedTable).where(ExtractedTable.document_id == doc.id)).scalars().all()
    )
    runs = [
        {
            "id": r.id,
            "version": r.run_version,
            "status": r.status,
            "ocr_provider": r.ocr_provider,
            "classifier": r.classification_doc_type,
            "classifier_confidence": r.classification_confidence,
            "fields": r.field_count,
            "evidence": r.evidence_count,
            "duration_ms": r.duration_ms,
            "at": r.created_at.isoformat(),
        }
        for r in sorted(doc.runs, key=lambda r: r.created_at)
    ]
    return {
        "id": doc.id,
        "doc_type": doc.doc_type,
        "title": doc.title,
        "period": doc.period,
        "status": doc.status,
        "sha256": doc.sha256,
        "storage_key": doc.storage_key,
        "establishment_id": doc.establishment_id,
        "pages": [
            {
                "id": p.id,
                "page_number": p.page_number,
                "image_url": f"/api/v1/storage/{p.image_key}",
                "ocr_confidence": p.ocr_confidence,
            }
            for p in pages
        ],
        "tables": [
            {"name": t.name, "page": t.page_number, "columns": t.columns_json, "row_count": len(t.rows_json)}
            for t in tables
        ],
        "processing_runs": runs,
        "immutability_note": "Originals are stored immutably; re-processing creates new versioned runs.",
    }


@router.get("/documents/{document_id}/pages/{page_number}/image")
def get_page_image(
    document_id: str,
    page_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("documents.read")),
) -> Response:
    doc = db.get(Document, document_id)
    if doc is None:
        raise NotFoundError("Document", document_id)
    page = db.execute(
        select(DocumentPage)
        .where(DocumentPage.document_id == document_id)
        .where(DocumentPage.page_number == page_number)
    ).scalars().first()
    if page is None:
        raise NotFoundError("Document page", f"{document_id}#{page_number}")
    try:
        data = get_storage().get(page.image_key)
    except KeyError as exc:
        raise HTTPException(404, "Page image object missing.") from exc
    # PDF uploads serve as PDF; images keep image/png (audit B-1 follow-up)
    media = doc.mime_type or "image/png"
    return Response(content=data, media_type=media)


@router.get("/evidence/{evidence_id}")
def get_evidence(
    evidence_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("evidence.read")),
) -> dict:
    ev = db.get(Evidence, evidence_id)
    if ev is None:
        raise NotFoundError("Evidence", evidence_id)
    doc = db.get(Document, ev.document_id)
    return {
        "id": ev.id,
        "document_id": ev.document_id,
        "document_title": doc.title if doc else "",
        "doc_type": doc.doc_type if doc else "",
        "page_number": ev.page_number,
        "kind": ev.kind,
        "label": mask_text(ev.label),
        "extracted_text": mask_text(ev.extracted_text),
        "bbox": ev.bbox_json,
        "confidence": ev.confidence,
        "document_sha256": ev.document_sha256,
        "processing_run_id": ev.processing_run_id,
        "image_url": f"/api/v1/documents/{ev.document_id}/pages/{ev.page_number}/image",
        "masked": True,
        "masking_note": _MASKED_NOTE,
        "provenance": "Every evidence row pins document, page, region and content hash.",
    }


@router.get("/documents/{document_id}/evidence")
def document_evidence(
    document_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("evidence.read")),
    page_number: int | None = Query(None),
    limit: int = Query(500, le=2000),
) -> dict:
    if db.get(Document, document_id) is None:
        raise NotFoundError("Document", document_id)
    stmt = select(Evidence).where(Evidence.document_id == document_id).limit(limit)
    if page_number:
        stmt = select(Evidence).where(
            Evidence.document_id == document_id, Evidence.page_number == page_number
        ).limit(limit)
    rows = list(db.execute(stmt).scalars().all())
    return {
        "items": [
            {
                "id": e.id,
                "page_number": e.page_number,
                "kind": e.kind,
                "label": mask_text(e.label),
                "extracted_text": mask_text(e.extracted_text),
                "bbox": e.bbox_json,
                "confidence": e.confidence,
            }
            for e in rows
        ],
        "count": len(rows),
        "masked": True,
        "masking_note": _MASKED_NOTE,
    }
