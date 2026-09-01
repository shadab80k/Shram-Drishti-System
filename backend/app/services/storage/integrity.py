"""Storage/DB integrity verification (audit D-2).

Cross-checks the database's references against the object store:
- documents whose original storage object is missing,
- pages whose image object is missing,
- stored objects whose bytes no longer match the document's SHA-256,
- orphaned storage keys no document/page references.

Pure read-only verification: never mutates evidence, documents or storage.
Used by scripts/ops/verify_integrity.py (restore verification + runbook).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import Document, DocumentPage
from app.services.storage import ObjectStorage

logger = get_logger("app.integrity")


@dataclass
class IntegrityReport:
    documents_checked: int = 0
    pages_checked: int = 0
    missing_originals: list[dict] = field(default_factory=list)
    missing_page_images: list[dict] = field(default_factory=list)
    sha_mismatches: list[dict] = field(default_factory=list)
    orphaned_keys: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (
            self.missing_originals
            or self.missing_page_images
            or self.sha_mismatches
            or self.orphaned_keys
        )

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "documents_checked": self.documents_checked,
            "pages_checked": self.pages_checked,
            "missing_originals": self.missing_originals,
            "missing_page_images": self.missing_page_images,
            "sha_mismatches": self.sha_mismatches,
            "orphaned_keys": self.orphaned_keys,
            "note": (
                "All DB document references resolve in storage and hashes match."
                if self.ok
                else "Integrity violations detected; see lists. Restore from backup."
            ),
        }


def _document_reference_keys(db: Session) -> dict[str, str]:
    """Map every storage key referenced by documents/pages -> owning entity."""
    refs: dict[str, str] = {}
    for doc in db.execute(select(Document)).scalars():
        refs[doc.storage_key] = f"document:{doc.id}"
        for page in db.execute(
            select(DocumentPage).where(DocumentPage.document_id == doc.id)
        ).scalars():
            refs[page.image_key] = f"page:{doc.id}/p{page.page_number}"
    return refs


def verify_integrity(db: Session, storage: ObjectStorage) -> IntegrityReport:
    """Cross-check DB references against storage; read-only."""
    report = IntegrityReport()

    docs = list(db.execute(select(Document).order_by(Document.created_at)).scalars().all())
    pages = list(
        db.execute(
            select(DocumentPage).order_by(DocumentPage.document_id, DocumentPage.page_number)
        ).scalars().all()
    )
    report.documents_checked = len(docs)
    report.pages_checked = len(pages)

    # referenced keys -> owner (for orphan detection)
    referenced = _document_reference_keys(db)
    for doc in docs:
        if not storage.exists(doc.storage_key):
            report.missing_originals.append(
                {"document_id": doc.id, "title": doc.title, "storage_key": doc.storage_key}
            )
            continue  # cannot hash-check a missing object
        data = storage.get(doc.storage_key)
        actual = hashlib.sha256(data).hexdigest()
        if actual != doc.sha256:
            report.sha_mismatches.append(
                {
                    "document_id": doc.id,
                    "title": doc.title,
                    "storage_key": doc.storage_key,
                    "stored_sha256": doc.sha256,
                    "actual_sha256": actual,
                }
            )

    for page in pages:
        if not storage.exists(page.image_key):
            report.missing_page_images.append(
                {
                    "document_id": page.document_id,
                    "page_number": page.page_number,
                    "image_key": page.image_key,
                }
            )

    # storage keys nothing references (leftovers from failed runs, deletions
    # that missed storage, or a restored-partial backup). Ground-truth
    # sidecars (*.gt.json) sit next to corpus pages by design - they feed
    # the deterministic mock OCR - so they are known auxiliary keys, not
    # orphans.
    from app.services.storage.local import LocalFilesystemStorage  # noqa: PLC0415

    if isinstance(storage, LocalFilesystemStorage):
        for key in storage.list_keys():
            if key in referenced or key.endswith(".gt.json"):
                continue
            report.orphaned_keys.append(key)

    logger.info(
        "integrity.verified",
        documents=report.documents_checked,
        missing_originals=len(report.missing_originals),
        missing_pages=len(report.missing_page_images),
        sha_mismatches=len(report.sha_mismatches),
        orphans=len(report.orphaned_keys),
        ok=report.ok,
    )
    return report
