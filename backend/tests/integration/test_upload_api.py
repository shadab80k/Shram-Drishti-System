"""Integration tests for the document upload endpoint (audit B-1).

Covers: happy path (PNG + PDF), MIME allowlist via magic bytes (415),
size limit (413), RBAC (403 for non-admin), unknown establishment (404),
duplicate idempotency, audit-event creation and ProcessingRun creation.
Pipeline logic itself is NOT re-tested here (it has its own e2e coverage).
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from app.main import app

ADMIN = {"Authorization": "Bearer admin-token-1"}
INSPECTOR = {"Authorization": "Bearer inspector-token-1"}

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"  # PNG magic
    + b"\x00\x00\x00\rIHDR" + b"\x00" * 13
    + b"rest-of-png-payload"
)
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"jpeg-body" * 100
PDF_BYTES = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>"
TEXT_BYTES = b"just some plain text, definitely not an image"


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def establishment_id(db):
    from app.models import Establishment

    est = Establishment(code="UP-EST-1", name="Upload Test Est", sector="s")
    db.add(est)
    db.flush()
    est_id = est.id
    est.code = f"UP-EST-1-{est_id[:8]}"  # keep unique across the session db
    db.commit()
    return est_id


def _upload(client, establishment_id, data, filename="page.png", **form_extra):
    return client.post(
        "/api/v1/documents/upload",
        headers=ADMIN,
        files={"file": (filename, io.BytesIO(data), "application/octet-stream")},
        data={"establishment_id": establishment_id, **form_extra},
    )


def test_upload_png_happy_path(client, establishment_id, db):
    r = _upload(client, establishment_id, PNG_BYTES, doc_type="wage_register", period="2025-Q1-M1")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "processed"
    assert body["sha256"] and len(body["sha256"]) == 64
    assert body["storage_key"].startswith("documents/")
    assert body["processing_run"]["version"] == "pipeline-v1"
    assert body["processing_run"]["status"] == "ok"

    # document persisted with correct fields
    from app.models import Document

    doc = db.get(Document, body["id"])
    assert doc is not None
    assert doc.doc_type == "wage_register"
    assert doc.establishment_id == establishment_id
    assert doc.mime_type == "image/png"

    # ProcessingRun + page row created
    assert doc.runs, "processing run missing"
    assert len(doc.runs) == 1
    assert [p.page_number for p in doc.pages] == [1]


def test_upload_pdf_accepted(client, establishment_id, db):
    r = _upload(client, establishment_id, PDF_BYTES, filename="licence.pdf", doc_type="licence")
    assert r.status_code == 201, r.text
    assert r.json()["sha256"]
    from app.models import Document

    doc = db.get(Document, r.json()["id"])
    assert doc.mime_type == "application/pdf"


def test_upload_jpeg_accepted(client, establishment_id):
    r = _upload(client, establishment_id, JPEG_BYTES, filename="scan.jpg")
    assert r.status_code == 201, r.text


def test_upload_rejects_wrong_content_415(client, establishment_id):
    # text bytes with a lying image content-type still rejected (magic check)
    r = _upload(client, establishment_id, TEXT_BYTES, filename="fake.png")
    assert r.status_code == 415
    err = r.json()["error"]
    assert err["code"] == "unsupported_media_type"
    assert "Allowed" in err["message"]


def test_upload_rejects_oversized_413(client, establishment_id, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(
        type(get_settings()), "max_upload_bytes", property(lambda self: 100)
    )
    r = _upload(client, establishment_id, PNG_BYTES + b"x" * 500)
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "upload_too_large"


def test_upload_rejects_empty_file(client, establishment_id):
    r = _upload(client, establishment_id, b"")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "upload_empty"


def test_upload_rejects_unknown_doc_type(client, establishment_id):
    r = _upload(client, establishment_id, PNG_BYTES, doc_type="not_a_type")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_upload_unknown_establishment_404(client):
    r = _upload(client, "00000000-0000-0000-0000-000000000000", PNG_BYTES)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_upload_requires_admin_role(client, establishment_id):
    r = client.post(
        "/api/v1/documents/upload",
        headers=INSPECTOR,
        files={"file": ("page.png", io.BytesIO(PNG_BYTES), "image/png")},
        data={"establishment_id": establishment_id},
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


def test_upload_requires_auth(client, establishment_id):
    r = client.post(
        "/api/v1/documents/upload",
        files={"file": ("page.png", io.BytesIO(PNG_BYTES), "image/png")},
        data={"establishment_id": establishment_id},
    )
    assert r.status_code == 401


def test_duplicate_upload_returns_original(client, establishment_id, db):
    r1 = _upload(client, establishment_id, PNG_BYTES, filename="a.png", doc_type="wage_register")
    assert r1.status_code == 201
    r2 = _upload(client, establishment_id, PNG_BYTES, filename="different-name.png", doc_type="wage_register")
    assert r2.status_code == 200
    assert r2.json()["id"] == r1.json()["id"]
    assert r2.json()["duplicate"] is True


def test_upload_creates_audit_event(client, establishment_id, db):
    _upload(client, establishment_id, PNG_BYTES, doc_type="wage_register")
    from app.models import AuditLog

    events = (
        db.query(AuditLog)
        .filter(AuditLog.action == "document.uploaded")
        .all()
    )
    assert events, "upload audit event missing"
    latest = events[-1]
    assert latest.actor == "admin"
    assert latest.resource_type == "document"
    assert latest.status == "success"
    assert latest.request_id != "-", "request_id not propagated to audit row (S-7 relation)"
    assert latest.hash, "hash-chained audit row"


def test_upload_rejects_colon_in_filename(client, establishment_id):
    # ':' in a storage key parses as a drive letter (Windows) / ADS stream
    # (NTFS), so the resolver rejects it everywhere; the API must reject it
    # with a 422 rather than surfacing a 500 from ingest.
    r = _upload(client, establishment_id, PNG_BYTES, filename="report:2025.png")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
