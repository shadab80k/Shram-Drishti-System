# ADR-0006: PostgreSQL as a verified first-class path, not a claim

- **Status:** Accepted
- **Date:** 2026-09-01

## Context

"PostgreSQL-ready" is easy to write and worthless to a reviewer unless it has been
executed. The project default is SQLite (zero-setup dev), which risks the classic
failure mode: migrations and queries that quietly work on SQLite and break on
PostgreSQL (batch-alteration semantics, JSON types, tz handling, driver presence).

## Decision

1. `psycopg[binary]` is a real dependency (not an optional extra) — the production
   URL `postgresql+psycopg://…` must work after `pip install .` with no extra step.
2. Alembic migrations are written batch-mode (`render_as_batch`) so one migration set
   runs on both engines; the app's SQLite PRAGMAs are gated on the URL prefix.
3. Verification is executed, not assumed: on a real PostgreSQL 18.4 cluster we ran
   `alembic upgrade head` (25 tables), booted the app, and asserted
   `/api/v1/health/ready → {database: ok}` plus an authenticated API call.
4. CI re-proves it continuously: a `postgres-smoke` job (postgres:16 service) runs
   migrations + health/readiness + an authenticated request on every push.

## Consequences

- "PostgreSQL supported" is a tested statement backed by CI, not README optimism.
- Divergence between engines would surface in CI before it reaches production.
- Honest remaining gap: performance/scale behavior under PG (connection pooling tuning,
   pgvector retrieval, concurrent write load) is still pilot-phase work; this ADR
   covers correctness of the schema/session path only.
