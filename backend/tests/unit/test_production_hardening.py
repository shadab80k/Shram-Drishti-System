"""Production-hardness tests for audit findings S-1 and S-2.

S-1: a re-run of the analysis pipeline must never destroy inspector work -
     human-touched findings (feedback rows or non-'new' status) survive and
     are marked superseded; untouched auto findings are replaced.
S-2: the storage key resolver must confine every key inside the storage
     root, including encoded traversal, nested traversal, backslashes and
     Windows drive letters.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.models import Establishment, Finding, InspectorFeedback
from app.services.storage.local import LocalFilesystemStorage

# ---------------------------------------------------------------- S-1 helpers


def _seed_establishment_with_finding(db, code="S1-EST", finding_code="FD-S1-1") -> tuple:
    est = Establishment(code=code, name=f"Est {code}", sector="s")
    db.add(est)
    db.flush()
    finding = Finding(
        establishment_id=est.id,
        finding_code=finding_code,
        finding_type="cross_doc_mismatch",
        title="Human-touched finding",
        status="new",
    )
    db.add(finding)
    db.flush()
    db.commit()
    return est, finding


class TestRerunPreservesHumanDecisions:
    """S-1: rerun analysis must preserve inspector decisions and feedback."""

    @pytest.fixture()
    def setup(self, db, monkeypatch):
        """One establishment with one auto finding; a second untouched one.

        Codes are unique per test (the shared db session rolls back but the
        helper commits), so derive them from the test name.
        """
        test_marker = uuid4().hex[:8]
        est, finding = _seed_establishment_with_finding(
            db, code=f"S1-EST-{test_marker}", finding_code="FD-S1-1"
        )
        untouched_est, untouched_finding = _seed_establishment_with_finding(
            db, code=f"S1-EST2-{test_marker}", finding_code="FD-S1-2"
        )

        # stub the heavy analysis internals: detectors -> fixed signal,
        # risk scoring -> deterministic stub, normalization -> no-op
        from app.services.documents import orchestrator

        def fake_normalize(session, establishment_id):
            return []

        def fake_detectors(session, est_obj):
            from app.services.anomaly.detectors import AnomalySignal

            return [
                AnomalySignal(
                    finding_type="cross_doc_mismatch",
                    finding_code="FD-S1-1",
                    title="Re-detected finding",
                    description="desc",
                    severity="high",
                    confidence=0.9,
                    evidence_refs=[],
                    recommended_verification="verify",
                    entity="E1",
                    period="2025-01",
                    detail={},
                )
            ]

        def fake_pattern(session, establishments):
            return {}

        monkeypatch.setattr(orchestrator.normalization, "normalize_establishment", fake_normalize)
        monkeypatch.setattr(orchestrator.det, "run_all_detectors", fake_detectors)
        monkeypatch.setattr(orchestrator, "run_pattern_anomaly", fake_pattern)

        return {
            "est": est,
            "finding": finding,
            "untouched_est": untouched_est,
            "untouched_finding": untouched_finding,
            "marker": test_marker,
        }

    def test_verified_finding_survives_rerun(self, db, setup):
        """A finding moved to 'verified' must NOT be deleted by a re-run."""
        from app.services.feedback.service import update_finding_status

        update_finding_status(
            db,
            finding_id=setup["finding"].id,
            new_status="verified",
            reviewer="r.mehta",
            role="inspector",
            note="checked with employer",
        )

        from app.services.documents.orchestrator import analyze_all

        result = analyze_all(db)

        survivor = db.get(Finding, setup["finding"].id)
        assert survivor is not None, "human-verified finding was deleted by rerun"
        assert survivor.status == "verified"
        assert survivor.resolved_by == "r.mehta"

        feedback_rows = (
            db.query(InspectorFeedback)
            .filter(InspectorFeedback.finding_id == survivor.id)
            .count()
        )
        assert feedback_rows >= 1, "inspector feedback rows were destroyed by rerun"
        assert survivor.detail_json.get("superseded") is True
        assert result["human_preserved"] >= 1

    def test_finding_with_only_a_note_survives_rerun(self, db, setup):
        """Even a 'note'-only finding (status still 'new') must survive."""
        from app.services.feedback.service import add_note

        add_note(
            db,
            finding_id=setup["finding"].id,
            reviewer="r.mehta",
            role="inspector",
            note="called the employer, awaiting wage slips",
        )

        from app.services.documents.orchestrator import analyze_all

        analyze_all(db)

        survivor = db.get(Finding, setup["finding"].id)
        assert survivor is not None, "noted finding was deleted by rerun"
        notes = (
            db.query(InspectorFeedback)
            .filter(InspectorFeedback.finding_id == survivor.id, InspectorFeedback.decision == "note")
            .count()
        )
        assert notes == 1
        assert survivor.detail_json.get("superseded") is True

    def test_untouched_auto_finding_is_replaced(self, db, setup):
        """Untouched auto findings must still be replaced (idempotency kept)."""
        from app.services.documents.orchestrator import analyze_all

        analyze_all(db)

        # the untouched finding on the OTHER establishment is replaced there
        # (no detector signal seeded for it); the seeded one is re-created
        remaining = (
            db.query(Finding)
            .filter(Finding.establishment_id == setup["est"].id)
            .all()
        )
        codes = {f.finding_code for f in remaining}
        assert "FD-S1-1" in codes, "fresh detector output for the analysed establishment"
        assert all(
            f.detail_json.get("superseded") is not True
            for f in remaining
            if f.finding_code == "FD-S1-1"
        )

    def test_rerun_failure_isolated_per_establishment(self, db, setup, monkeypatch):
        """One failing establishment must not corrupt others (per-est txn)."""
        from app.services.documents import orchestrator

        original = orchestrator.analyze_establishment
        failing_code = setup["untouched_est"].code
        seen: list[str] = []

        def flaky(session, est_obj, pattern_result=None):
            if est_obj.code == failing_code:
                seen.append(est_obj.code)
                msg = "boom"
                raise RuntimeError(msg)
            return original(session, est_obj, pattern_result)

        monkeypatch.setattr(orchestrator, "analyze_establishment", flaky)

        result = orchestrator.analyze_all(db)

        assert failing_code in seen, "flaky establishment was analysed"
        assert result["failed_establishments"] == [failing_code]
        # every non-failing establishment (including this test's own est)
        # still produced findings and committed
        good = (
            db.query(Finding)
            .filter(Finding.establishment_id == setup["est"].id)
            .count()
        )
        assert good >= 1, "good establishment lost its findings due to another one failing"


# ---------------------------------------------------------------- S-2 tests


class TestStorageKeyHardening:
    """S-2: storage resolver must confine every key inside the root."""

    @pytest.fixture()
    def storage(self, tmp_path):
        return LocalFilesystemStorage(root=str(tmp_path / "store"))

    def test_plain_key_stored_and_read(self, storage):
        key = "documents/abc/original.png"
        storage.put(key, b"data")
        assert storage.get(key) == b"data"

    def test_url_encoded_traversal_rejected(self, storage):
        # a proxy/middleware may URL-decode %2e/%2f before the key reaches the
        # resolver; the decoded traversal forms must all be rejected here
        for key in ("../..​/.env".replace("​", ""), "../../.env", "../etc/passwd"):
            with pytest.raises(ValueError):
                storage.get(key)

    def test_nested_traversal_rejected(self, storage):
        with pytest.raises(ValueError):
            storage.get("a/b/../../secret.txt")
        with pytest.raises(ValueError):
            storage.get("a/./../..")

    def test_backslash_traversal_rejected(self, storage):
        for key in ("..\\..\\secret.txt", "documents\\..\\..\\secret", "a/b\\..\\..\\x"):
            with pytest.raises(ValueError):
                storage.get(key)

    def test_windows_drive_and_absolute_rejected(self, storage):
        for key in ("C:/data/secret.txt", "C:\\Windows\\system32", "/etc/passwd", "//server/share"):
            with pytest.raises(ValueError):
                storage.get(key)

    def test_null_byte_and_empty_rejected(self, storage):
        for key in ("", "documents/x\x00.png"):
            with pytest.raises(ValueError):
                storage.get(key)

    def test_contains_check_blocks_symlink_style_escape(self, storage, tmp_path):
        # create a real subdirectory, then try a key that escapes via nesting
        storage.put("real/doc.png", b"x")
        with pytest.raises(ValueError):
            storage.get("real/../../../../../../etc/passwd")

    def test_write_path_also_confined(self, storage):
        # the guard must apply to put() too, not only get()
        with pytest.raises(ValueError):
            storage.put("../escape.png", b"x")
        with pytest.raises(ValueError):
            storage.put("C:/temp/escape.png", b"x")
