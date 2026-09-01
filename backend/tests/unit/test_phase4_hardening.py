"""Regression tests for audit-hardening Phase 4 (A-1, S-7, S-8, S-4)."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.conftest import REPO_ROOT as _CONFTEST_ROOT  # noqa: F401  (sys.path marker)

# conftest's REPO_ROOT is the *parent* of the backend repo (parents[3]);
# the corpus lives in the repo itself
REPO = Path(__file__).resolve().parents[3]

from app.models import (  # noqa: E402 (REPO must be defined for corpus paths above)
    Document,
    Establishment,
    Evidence,
    ExtractedField,
)
from app.services.documents.pipeline import ingest_corpus_document  # noqa: E402
from app.services.storage import get_storage  # noqa: E402

# EST-0001 is a clean-tier corpus establishment (noise_pct=0)
_CORPUS_SRC = REPO / "data" / "storage" / "EST-0001"
_PNG_BY_TYPE = {
    "wage_register": "wage_register_p1.png",
    "attendance_register": "attendance_register_p1.png",
    "epf_statement": "epf_statement_p1.png",
    "licence": "licence_p1.png",
}


def _make_establishment(db: Session, code: str) -> Establishment:
    est = Establishment(code=code, name=f"Est {code}")
    db.add(est)
    db.flush()
    return est


def _ingest_golden_page(db: Session, code: str, doc_type: str) -> Document:
    """Copy one real golden page + GT sidecar into the test storage, ingest it."""
    png_name = _PNG_BY_TYPE[doc_type]
    src_png = _CORPUS_SRC / png_name
    src_gt = _CORPUS_SRC / (png_name + ".gt.json")
    if not src_png.exists():
        pytest.skip(f"corpus page {png_name} not generated yet")

    storage = get_storage()  # same singleton the pipeline reads from
    storage.put(f"{code}/{png_name}", src_png.read_bytes())
    storage.put(f"{code}/{png_name}.gt.json", src_gt.read_bytes())

    est = _make_establishment(db, code)
    return ingest_corpus_document(
        db,
        est,
        {
            "doc_type": doc_type,
            "period": "2025-Q1-M1",
            "image_key": f"{code}/{png_name}",
            "page_number": 1,
            "noise_pct": 0,
        },
    )


class TestTableCellBboxProvenance:
    """A-1: table-cell evidence must carry the region it was extracted from."""

    def test_table_cell_evidence_has_bbox_from_source_row(self, db):
        doc = _ingest_golden_page(db, "A1-BBOX-01", "wage_register")

        cells = list(
            db.execute(
                select(Evidence).where(
                    Evidence.document_id == doc.id, Evidence.kind == "table_cell"
                )
            ).scalars().all()
        )
        assert cells, "wage register extraction must produce table cells"
        # golden OCR rows carry bboxes -> every cell must be traceable
        assert all(c.bbox_json is not None for c in cells)
        assert all(len(c.bbox_json) == 4 for c in cells)
        assert all(b[0] < b[2] and b[1] < b[3] for b in (c.bbox_json for c in cells))

        # source rows are documented as ocr_line evidence on the same page
        ocr_lines = list(
            db.execute(
                select(Evidence).where(
                    Evidence.document_id == doc.id, Evidence.kind == "ocr_line"
                )
            ).scalars().all()
        )
        assert ocr_lines, "source OCR line evidence exists"

    def test_extracted_fields_share_cell_bbox(self, db):
        doc = _ingest_golden_page(db, "A1-BBOX-02", "attendance_register")

        fields = list(
            db.execute(
                select(ExtractedField).where(ExtractedField.document_id == doc.id)
            ).scalars().all()
        )
        assert fields
        assert all(f.bbox_json is not None for f in fields)
        assert all(len(f.bbox_json) == 4 for f in fields)

    def test_cell_bbox_tiles_the_source_row(self, db):
        """Cell regions horizontally tile their source OCR row: adjacent cells touch."""
        doc = _ingest_golden_page(db, "A1-BBOX-03", "epf_statement")

        cells = list(
            db.execute(
                select(Evidence).where(
                    Evidence.document_id == doc.id, Evidence.kind == "table_cell"
                )
            ).scalars().all()
        )
        assert cells
        rows: dict[tuple[int, int], list[list[int]]] = {}
        for c in cells:
            x0, y0, x1, y1 = c.bbox_json
            rows.setdefault((y0, y1), []).append([x0, y0, x1, y1])
        assert rows, "cells grouped into source rows"
        for (y0, y1), row_boxes in rows.items():
            assert len(row_boxes) > 1, f"row y={y0}..{y1} has multiple cells"
            row_boxes.sort(key=lambda b: b[0])
            for left, right in zip(row_boxes, row_boxes[1:], strict=False):
                assert left[2] == right[0], (
                    "adjacent cells on one source row must tile the row geometry"
                )

    def test_bbox_absent_when_ocr_has_no_geometry(self, db):
        """Honest fallback: no sidecar/no bbox -> cell evidence stays null bbox."""
        storage = get_storage()  # same singleton the pipeline reads from
        code = "A1-BBOX-04"
        # a real PNG with no .gt.json sidecar -> mock OCR recognizes nothing.
        # Rendered in-test so it runs even without a locally generated corpus
        # (data/storage/ is gitignored, so CI has no corpus pages).
        buf = io.BytesIO()
        Image.new("RGB", (64, 32), "white").save(buf, format="PNG")
        storage.put(f"{code}/blank.png", buf.getvalue())
        est = _make_establishment(db, code)
        doc = ingest_corpus_document(
            db,
            est,
            {"doc_type": "licence", "period": "", "image_key": f"{code}/blank.png", "page_number": 1},
        )
        cells = list(
            db.execute(
                select(Evidence).where(
                    Evidence.document_id == doc.id, Evidence.kind == "table_cell"
                )
            ).scalars().all()
        )
        # no sidecar -> no lines -> no table cells; nothing fabricated
        assert cells == []
