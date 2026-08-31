"""Documents + Evidence API: browse, page image serving, evidence detail."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models import Document, DocumentPage, Evidence, ExtractedTable
from app.security import User, require_permission
from app.services.storage import get_storage

router = APIRouter(tags=["documents"])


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
        raise HTTPException(404, f"Image object missing: {page.image_key}") from exc
    return Response(content=data, media_type="image/png")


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
        "label": ev.label,
        "extracted_text": ev.extracted_text,
        "bbox": ev.bbox_json,
        "confidence": ev.confidence,
        "document_sha256": ev.document_sha256,
        "processing_run_id": ev.processing_run_id,
        "image_url": f"/api/v1/documents/{ev.document_id}/pages/{ev.page_number}/image",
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
                "label": e.label,
                "extracted_text": e.extracted_text,
                "bbox": e.bbox_json,
                "confidence": e.confidence,
            }
            for e in rows
        ],
        "count": len(rows),
    }
