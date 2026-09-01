"""D-2: storage/DB integrity verification detects orphans, missing
references and corrupted (bad-restore) objects without ever mutating data."""

from __future__ import annotations

import hashlib
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import Document, DocumentPage
from app.services.storage import get_storage
from app.services.storage.integrity import verify_integrity
from tests.unit.test_phase4_hardening import _make_establishment


def _seed_document(db: Session, marker: str, data: bytes) -> Document:
    storage = get_storage()
    est = _make_establishment(db, f"D2-EST-{marker}")
    key = f"documents/d2-{marker}/original.png"
    storage.put(key, data)
    doc = Document(
        establishment_id=est.id,
        doc_type="wage_register",
        title=f"d2-{marker}",
        storage_key=key,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
        status="processed",
    )
    db.add(doc)
    db.flush()
    db.add(DocumentPage(document_id=doc.id, page_number=1, image_key=key))
    db.commit()
    return doc


class TestStorageIntegrityVerification:
    def test_healthy_state_passes(self, db):
        doc = _seed_document(db, uuid4().hex[:8], b"healthy bytes")
        report = verify_integrity(db, get_storage())
        # this document contributes no violations of any kind
        assert all(m["document_id"] != doc.id for m in report.missing_originals)
        assert all(m["document_id"] != doc.id for m in report.sha_mismatches)
        assert all(m["document_id"] != doc.id for m in report.missing_page_images)

    def test_missing_storage_object_detected(self, db):
        doc = _seed_document(db, uuid4().hex[:8], b"original bytes")
        # simulate a lost storage object (restore that missed files)
        target = get_storage()._resolve(doc.storage_key)  # noqa: SLF001 (test-only)
        target.unlink()

        report = verify_integrity(db, get_storage())
        assert not report.ok
        found = [m for m in report.missing_originals if m["document_id"] == doc.id]
        assert found, "missing original must be detected"
        assert found[0]["storage_key"] == doc.storage_key
        # the same document's page image (same key) must also flag
        page_flag = [
            m for m in report.missing_page_images if m["document_id"] == doc.id
        ]
        assert page_flag

    def test_corrupted_restore_detected_via_sha_mismatch(self, db):
        doc = _seed_document(db, uuid4().hex[:8], b"authentic content")
        # overwrite the stored bytes behind the abstraction's back, like a
        # corrupted or partial backup restore would
        target = get_storage()._resolve(doc.storage_key)  # noqa: SLF001 (test-only)
        target.write_bytes(b"corrupted content")

        report = verify_integrity(db, get_storage())
        assert not report.ok
        mismatch = [m for m in report.sha_mismatches if m["document_id"] == doc.id]
        assert mismatch
        assert mismatch[0]["actual_sha256"] == hashlib.sha256(b"corrupted content").hexdigest()
        assert mismatch[0]["stored_sha256"] == doc.sha256

    def test_orphaned_storage_key_detected(self, db):
        marker = uuid4().hex[:8]
        get_storage().put(f"documents/rogue-{marker}/orphan.png", b"nobody references me")

        report = verify_integrity(db, get_storage())
        assert f"documents/rogue-{marker}/orphan.png" in report.orphaned_keys
        assert not report.ok

    def test_report_dict_is_json_serializable(self, db):
        _seed_document(db, uuid4().hex[:8], b"serializable")
        import json

        payload = verify_integrity(db, get_storage()).to_dict()
        assert json.loads(json.dumps(payload))["documents_checked"] >= 1
