"""S-8: PII-shaped values are masked in API responses while the raw
evidence stored in the DB stays byte-identical (provenance untouched)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.masking import mask_text
from app.main import app
from app.models import Document, DocumentPage, Evidence
from tests.unit.test_phase4_hardening import _make_establishment

ADMIN = {"Authorization": "Bearer admin-token-1"}

# Aadhaar-shaped, PAN-shaped and phone-shaped synthetic values (all fake)
RAW_TEXT = "contact 9876543210 id 4321 8765 4321 pan ABCDE1234F end"
MASKED_TEXT = mask_text(RAW_TEXT)
assert RAW_TEXT != MASKED_TEXT, "fixture must actually exercise masking"


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def evidence_row(db: Session) -> Evidence:
    marker = uuid4().hex[:8]
    est = _make_establishment(db, f"S8-EST-{marker}")
    doc = Document(
        establishment_id=est.id,
        doc_type="wage_register",
        title=f"masked-{marker}",
        storage_key=f"documents/x{marker}/original.png",
        sha256="0" * 64,
        size_bytes=1,
        status="processed",
    )
    db.add(doc)
    db.flush()
    page = DocumentPage(document_id=doc.id, page_number=1, image_key=f"x{marker}/p1.png")
    db.add(page)
    ev = Evidence(
        document_id=doc.id,
        page_number=1,
        kind="ocr_line",
        label=RAW_TEXT[:80],
        extracted_text=RAW_TEXT,
        bbox_json=[1, 2, 3, 4],
        confidence=0.9,
        document_sha256=doc.sha256,
    )
    db.add(ev)
    db.commit()
    return ev


class TestApiMaskingBoundary:
    def test_evidence_endpoint_masks_response_but_db_stays_raw(self, db, client, evidence_row):
        r = client.get(f"/api/v1/evidence/{evidence_row.id}", headers=ADMIN)
        assert r.status_code == 200

        body = r.json()
        assert body["masked"] is True
        # response never carries the raw PII-shaped values
        assert body["extracted_text"] == MASKED_TEXT
        assert RAW_TEXT not in body["extracted_text"]
        assert "9876543210" not in body["extracted_text"]
        assert "4321 8765 4321" not in body["extracted_text"]
        assert "ABCDE1234F" not in body["extracted_text"]

        # the stored evidence row remains the raw original (immutable provenance)
        db.expire_all()
        fresh = db.get(Evidence, evidence_row.id)
        assert fresh.extracted_text == RAW_TEXT
        assert fresh.label == RAW_TEXT[:80]

    def test_document_evidence_list_is_masked(self, db, client, evidence_row):
        r = client.get(f"/api/v1/documents/{evidence_row.document_id}/evidence", headers=ADMIN)
        assert r.status_code == 200

        body = r.json()
        assert body["masked"] is True
        assert body["count"] >= 1
        for item in body["items"]:
            assert item["extracted_text"] == mask_text(item["extracted_text"])
        raw_texts = [i["extracted_text"] for i in body["items"]]
        assert all(RAW_TEXT not in t for t in raw_texts)

    def test_masking_is_reversible_free_no_op_for_clean_text(self):
        """Clean text (no PII shapes) passes through unchanged."""
        clean = "WAGE REGISTER | EMP_ID | DAYS_PAID | GROSS"
        assert mask_text(clean) == clean

    def test_masking_keeps_first_and_last_chars(self):
        """Masked tokens stay recognizable (auditability) but not usable."""
        masked = mask_text("9876543210")
        assert masked[0] == "9"
        assert masked[-1] == "0"
        assert "*" in masked
        assert masked != "9876543210"
