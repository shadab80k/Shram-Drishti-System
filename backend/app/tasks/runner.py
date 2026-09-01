"""Background task runner + keyed locks (audit B-2), zero new dependencies.

In-process design that preserves the existing task interface:

- `submit(fn, key=...)` enqueues work on a small worker pool and returns a
  job id immediately; HTTP requests never block on long pipelines.
- `acquire_lock(key)` / `release_lock` are process-wide re-entry guards so
  the same establishment/pipeline can never be analysed concurrently by
  two overlapping requests in this process.
- The synchronous path stays available: call the callable directly (or
  `submit(..., background=False)`) and nothing about the behaviour changes.
- A Redis/Celery adapter would implement this same interface later; the
  rest of the app never learns the difference.
"""

from __future__ import annotations

import contextlib
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from app.core.logging import get_logger

logger = get_logger("app.tasks")

_MAX_WORKERS = 2  # small: pipelines are DB+CPU bound, not IO-parallel


@dataclass
class Job:
    id: str
    key: str
    status: str = "queued"  # queued|running|completed|failed|skipped
    submitted_at: float = field(default_factory=lambda: -1.0)
    started_at: float | None = None
    finished_at: float | None = None
    result: Any = None
    error: str | None = None


class KeyedLock:
    """Process-wide, non-reentrant try-lock: second acquirer gets False."""

    def __init__(self) -> None:
        self._guards: dict[str, threading.Lock] = {}
        self._held: set[str] = set()
        self._registry_lock = threading.Lock()

    def acquire(self, key: str) -> bool:
        with self._registry_lock:
            guard = self._guards.setdefault(key, threading.Lock())
        if not guard.acquire(blocking=False):
            return False
        with self._registry_lock:
            self._held.add(key)
        return True

    def release(self, key: str) -> None:
        with self._registry_lock:
            guard = self._guards.get(key)
            self._held.discard(key)
        if guard is not None:
            # already-released guards are fine: release is idempotent
            with contextlib.suppress(RuntimeError):
                guard.release()

    def is_held(self, key: str) -> bool:
        with self._registry_lock:
            return key in self._held


class TaskRunner:
    """Minimal in-process runner: submit, lock, track. Interface-compatible
    slot for a future Redis/Celery adapter."""

    def __init__(self, max_workers: int = _MAX_WORKERS) -> None:
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="sd-task")
        self._jobs: dict[str, Job] = {}
        self._jobs_lock = threading.Lock()
        self._locks = KeyedLock()
        self._shutting_down = False

    # -- submission -----------------------------------------------------

    def submit(
        self,
        fn: Callable[[], Any],
        key: str,
        background: bool = True,
    ) -> Job:
        """Run `fn` guarded by `key`.

        background=True  -> worker pool; returns a queued Job immediately
        background=False -> runs inline (current synchronous behaviour)
        """
        if not background:
            return self._execute(fn, key)

        if self._shutting_down:
            job = Job(id=uuid.uuid4().hex[:16], key=key, status="failed")
            job.error = "runner is shutting down"
            self._record(job)
            return job

        job = Job(id=uuid.uuid4().hex[:16], key=key)
        self._record(job)

        def _wrapped() -> None:
            executed = self._execute_into(fn, key, job)
            if not executed:
                self._finish_record(job)

        self._pool.submit(_wrapped)
        return job

    # -- synchronous execution path ---------------------------------------

    def _execute(self, fn: Callable[[], Any], key: str) -> Job:
        job = Job(id=uuid.uuid4().hex[:16], key=key, status="running")
        self._record(job)
        executed = self._execute_into(fn, key, job)
        if not executed:
            self._finish_record(job)
        return job

    def _execute_into(self, fn: Callable[[], Any], key: str, job: Job) -> bool:
        """Run fn under the key lock; update the job. False => skipped."""
        import time

        if not self._locks.acquire(key):
            job.status = "skipped"
            job.error = f"another job holds the lock for '{key}'"
            logger.warning("task.skipped_lock_held", job_id=job.id, key=key)
            return False
        try:
            job.status = "running"
            job.started_at = time.time()
            logger.info("task.started", job_id=job.id, key=key)
            try:
                job.result = fn()
                job.status = "completed"
            except Exception as exc:
                job.status = "failed"
                job.error = f"{type(exc).__name__}: {exc}"
                logger.exception("task.failed", job_id=job.id, key=key)
                raise
        finally:
            self._locks.release(key)
            job.finished_at = time.time()
            logger.info(
                "task.finished",
                job_id=job.id,
                key=key,
                status=job.status,
                duration_ms=int((job.finished_at - (job.started_at or job.finished_at)) * 1000),
            )
        return True

    # -- bookkeeping -------------------------------------------------------

    def _record(self, job: Job) -> None:
        with self._jobs_lock:
            self._jobs[job.id] = job

    def _finish_record(self, job: Job) -> None:
        import time

        job.finished_at = job.finished_at or time.time()

    def get_job(self, job_id: str) -> Job | None:
        with self._jobs_lock:
            return self._jobs.get(job_id)

    def list_jobs(self, limit: int = 50) -> list[dict]:
        with self._jobs_lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.id)
        return [vars(j) | {"id": j.id} for j in jobs[-limit:]]  # type: ignore[misc]

    def acquire_lock(self, key: str) -> bool:
        return self._locks.acquire(key)

    def release_lock(self, key: str) -> None:
        self._locks.release(key)

    def is_lock_held(self, key: str) -> bool:
        return self._locks.is_held(key)

    def shutdown(self, wait: bool = True) -> None:
        self._shutting_down = True
        self._pool.shutdown(wait=wait)


# single shared runner; FastAPI app lifetime owns shutdown via dispose_runner
_runner: TaskRunner | None = None
_runner_lock = threading.Lock()


def get_runner() -> TaskRunner:
    global _runner
    with _runner_lock:
        if _runner is None:
            _runner = TaskRunner()
        return _runner


def dispose_runner(wait: bool = True) -> None:
    global _runner
    with _runner_lock:
        if _runner is not None:
            _runner.shutdown(wait=wait)
            _runner = None
