# ADR-0005: In-process TaskRunner with keyed locks (not Redis/Celery)

- **Status:** Accepted
- **Date:** 2026-09-01

## Context

Full analysis over all establishments takes minutes. The synchronous admin endpoint
(`POST /admin/rerun-analysis`) blocks the HTTP request for that duration, and two
concurrent triggers could race each other through the pipeline. The textbook answer is
a broker (Redis + Celery/RQ) — but the project rules forbid requiring new
infrastructure for local development, and the deployment target (single FastAPI
process) has no broker to talk to.

## Decision

1. Ship an in-process `TaskRunner` (`app/tasks/runner.py`): a small `ThreadPoolExecutor`
   (2 workers), a job registry (`queued → running → completed | failed | skipped`),
   and a `KeyedLock` — process-wide, non-reentrant try-locks.
2. Submission is keyed: `submit(fn, key=...)`. If the key's lock is held, the second
   job is recorded as `skipped` (or answered `already_running` at the endpoint before
   enqueueing). A failure releases the lock, so the key stays runnable.
3. The synchronous path is preserved verbatim (`background=False` runs inline) — the
   existing endpoint and its API contract did not change.
4. New endpoints: `POST /admin/rerun-analysis/async` (202 + job id) and
   `GET /admin/jobs/{job_id}`. The worker thread opens its own DB session;
   per-establishment commit/rollback isolation (from the earlier human-work-preservation
   change) carries over unchanged.
5. The app lifespan disposes the runner on shutdown.

## Consequences

- Long analysis no longer blocks HTTP; concurrent duplicate runs are structurally
  impossible within the process.
- The `submit`/`get_job` surface is the contract a Redis/Celery adapter will
  implement later; callers never learn the transport.
- Limits are explicit: locks guard only this process (multi-worker deployments need
  the broker swap — documented, not solved here), and the job registry is in-memory
  (lost on restart; durable job state remains a production-phase item).
- Zero new dependencies; local dev stays Docker/Redis-free.
