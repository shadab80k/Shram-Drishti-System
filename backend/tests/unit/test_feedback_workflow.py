"""Unit tests: feedback workflow state machine + storage immutability."""

from __future__ import annotations

import pytest

from app.core.errors import ValidationAppError
from app.models import Finding
from app.services.feedback.service import update_finding_status
from app.services.storage.local import LocalFilesystemStorage


def _make_finding(db, code: str = "TEST-1") -> Finding:
    from app.models import Establishment

    est = Establishment(code=code, name=f"Test Est {code}", sector="s")
    db.add(est)
    db.flush()
    f = Finding(
        establishment_id=est.id,
        finding_code="FD-TEST-1",
        finding_type="missing_field",
        title="Test",
    )
    db.add(f)
    db.commit()
    return f


def test_status_transitions_valid(db):
    f = _make_finding(db, "T-A")
    update_finding_status(db, f.id, "under_review", reviewer="r.mehta", role="inspector")
    update_finding_status(db, f.id, "verified", reviewer="r.mehta", role="inspector")
    update_finding_status(db, f.id, "resolved", reviewer="r.mehta", role="inspector")
    assert f.status == "resolved"
    assert f.resolved_by == "r.mehta"


def test_illegal_transition_rejected(db):
    f = _make_finding(db, "T-B")
    update_finding_status(db, f.id, "dismissed", reviewer="r.mehta", role="inspector")
    with pytest.raises(ValidationAppError):
        update_finding_status(db, f.id, "verified", reviewer="r.mehta", role="inspector")


def test_invalid_status_rejected(db):
    f = _make_finding(db, "T-C")
    with pytest.raises(ValidationAppError):
        update_finding_status(db, f.id, "bogus_status", reviewer="r.mehta", role="inspector")


def test_storage_immutable(tmp_path):
    st = LocalFilesystemStorage(root=str(tmp_path))
    st.put("a/b.png", b"data-1")
    assert st.get("a/b.png") == b"data-1"
    with pytest.raises(RuntimeError):
        st.put("a/b.png", b"different-data")


def test_storage_identical_write_is_idempotent(tmp_path):
    st = LocalFilesystemStorage(root=str(tmp_path))
    st.put("x.png", b"same")
    assert st.put("x.png", b"same") == "x.png"


def test_storage_rejects_path_escape(tmp_path):
    st = LocalFilesystemStorage(root=str(tmp_path))
    with pytest.raises(ValueError):
        st.put("../escape.png", b"x")
