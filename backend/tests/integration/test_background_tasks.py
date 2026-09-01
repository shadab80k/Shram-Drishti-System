"""B-2: in-process TaskRunner + keyed locks — background submission,
concurrency guard, failure isolation, and the async admin endpoints."""

from __future__ import annotations

import threading
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.tasks import KeyedLock, TaskRunner, dispose_runner, get_runner
from tests.unit.test_phase4_hardening import _make_establishment

ADMIN = {"Authorization": "Bearer admin-token-1"}
INSPECTOR = {"Authorization": "Bearer inspector-token-1"}


@pytest.fixture()
def client():
    dispose_runner(wait=False)  # fresh runner per test
    with TestClient(app) as c:
        yield c
    dispose_runner(wait=False)


class TestKeyedLock:
    def test_acquire_release_cycle(self):
        lock = KeyedLock()
        assert lock.acquire("k") is True
        assert lock.is_held("k") is True
        # non-reentrant: second acquire fails while held
        assert lock.acquire("k") is False
        lock.release("k")
        assert lock.is_held("k") is False
        assert lock.acquire("k") is True
        lock.release("k")

    def test_independent_keys_do_not_block_each_other(self):
        lock = KeyedLock()
        assert lock.acquire("a") is True
        assert lock.acquire("b") is True
        lock.release("a")
        lock.release("b")

    def test_release_is_idempotent(self):
        lock = KeyedLock()
        lock.acquire("k")
        lock.release("k")
        lock.release("k")  # must not raise
        assert lock.acquire("k") is True


class TestTaskRunner:
    def test_background_job_completes(self):
        runner = TaskRunner(max_workers=1)
        try:
            job = runner.submit(lambda: 41 + 1, key="math")
            assert job.status in ("queued", "running", "completed")
            deadline = time.time() + 5
            while job.status not in ("completed", "failed") and time.time() < deadline:
                time.sleep(0.02)
            assert job.status == "completed"
            assert job.result == 42
            assert runner.get_job(job.id) is job
        finally:
            runner.shutdown(wait=True)

    def test_duplicate_key_submission_is_skipped_not_duplicated(self):
        """Core B-2 guarantee: the same pipeline never runs concurrently."""
        runner = TaskRunner(max_workers=2)
        try:
            started = threading.Event()

            def slow() -> str:
                started.set()
                time.sleep(0.4)
                return "done"

            first = runner.submit(slow, key="pipeline:x", background=True)
            started.wait(timeout=2)
            # first job holds the lock; a second submission must be skipped
            second = runner.submit(lambda: "should-not-run", key="pipeline:x", background=True)
            assert second.status == "skipped"
            assert "lock" in (second.error or "")

            deadline = time.time() + 5
            while first.status != "completed" and time.time() < deadline:
                time.sleep(0.02)
            assert first.result == "done"
        finally:
            runner.shutdown(wait=True)

    def test_failed_job_records_error_and_releases_lock(self):
        runner = TaskRunner(max_workers=1)
        try:
            def boom() -> None:
                msg = "pipeline exploded"
                raise RuntimeError(msg)

            job = runner.submit(boom, key="bad", background=True)
            deadline = time.time() + 5
            while job.status not in ("failed", "completed") and time.time() < deadline:
                time.sleep(0.02)
            assert job.status == "failed"
            assert "RuntimeError" in (job.error or "")
            # lock released after failure -> the key is runnable again.
            # status is set before the worker's finally releases the lock, so
            # wait for the release instead of racing the worker thread.
            deadline = time.time() + 5
            while runner.is_lock_held("bad") and time.time() < deadline:
                time.sleep(0.01)
            assert not runner.is_lock_held("bad")
            assert runner.submit(lambda: "ok", key="bad", background=False).result == "ok"
        finally:
            runner.shutdown(wait=True)

    def test_synchronous_mode_preserves_behaviour(self):
        """background=False runs inline: the existing synchronous contract."""
        runner = TaskRunner()
        try:
            job = runner.submit(lambda: "sync", key="sync-key", background=False)
            assert job.status == "completed"
            assert job.result == "sync"
        finally:
            runner.shutdown(wait=True)


class TestAsyncAdminEndpoints:
    def test_async_submission_returns_job_id(self, client, db):
        _make_establishment(db, f"B2-EST-{uuid4().hex[:8]}")
        db.commit()

        r = client.post("/api/v1/admin/rerun-analysis/async", headers=ADMIN)
        assert r.status_code == 202, r.text
        body = r.json()
        assert body["job_id"]
        # poll until the job settles
        deadline = time.time() + 30
        status = None
        while time.time() < deadline:
            s = client.get(f"/api/v1/admin/jobs/{body['job_id']}", headers=ADMIN)
            assert s.status_code == 200
            status = s.json()["status"]
            if status in ("completed", "failed", "skipped"):
                break
            time.sleep(0.05)
        assert status == "completed", client.get(
            f"/api/v1/admin/jobs/{body['job_id']}", headers=ADMIN
        ).json()

    def test_concurrent_submission_reports_already_running(self, client, db):
        _make_establishment(db, f"B2-EST2-{uuid4().hex[:8]}")
        db.commit()
        runner = get_runner()

        # hold the pipeline lock manually: simulates an in-flight run
        assert runner.acquire_lock("pipeline:analyze_all") is True
        try:
            r = client.post("/api/v1/admin/rerun-analysis/async", headers=ADMIN)
            assert r.status_code == 202
            assert r.json()["status"] == "already_running"
            assert r.json()["job_id"] is None
        finally:
            runner.release_lock("pipeline:analyze_all")

    def test_job_status_requires_admin(self, client):
        r = client.get("/api/v1/admin/jobs/whatever", headers=INSPECTOR)
        assert r.status_code == 403

    def test_unknown_job_404(self, client):
        r = client.get("/api/v1/admin/jobs/nope", headers=ADMIN)
        assert r.status_code == 404
