# Operations Runbook — Shram-Drishti AI

## Daily operations

### Start the stack (local development)

```bash
# from repo root (DB/storage paths are relative — always run from here)
python -m uvicorn app.main:app --port 8000
# frontend
cd frontend && npm run dev
```

Health: `GET /api/v1/health` (liveness) · `GET /api/v1/health/ready` (DB + storage checks)
· `GET /api/v1/metrics` (counts + severity/type breakdowns).

### Upload a document (browser)

Dashboard → **Documents** → switch the navbar role to **System Admin** (only roles with
the `documents.upload` permission see the upload panel) → pick establishment, document
type, optional period → drag & drop a PNG/JPEG/PDF (≤ 25 MB). The client pre-checks file
type by magic bytes and size; the backend re-validates from actual bytes and stays
authoritative (`415` unsupported type, `413` too large, `422` empty/unknown type,
`403` wrong role). Success shows document ID, SHA-256 and processing-run status and
refreshes the list. Re-uploading identical bytes for the same establishment returns an
explicit *duplicate (identical SHA-256)* state — nothing is double-stored.

API equivalent:

```bash
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer admin-token-1" \
  -F "file=@register_page.png" \
  -F "establishment_id=<id-from-/api/v1/establishments>" \
  -F "doc_type=wage_register" -F "period=2025-Q1-M1"
```

### Full rebuild from scratch

```bash
python scripts/dev/bootstrap.py --reset
```

Wipes DB + generated corpus + artifacts, then: migrations → KB seed → users → corpus
generation → ingest → full analysis (facts → detectors → findings → risk) → ML benchmark
→ evaluation report. Safe to re-run at any time; everything is regenerable.

### Re-run analysis only (new documents arrived)

Synchronous (blocks until every establishment is re-analysed):

```bash
curl -X POST http://localhost:8000/api/v1/admin/rerun-analysis \
  -H "Authorization: Bearer admin-token-1"
```

**Preferred — background job** (returns immediately; poll for completion):

```bash
# submit: 202 + {"job_id": "...", "status": "queued"}
curl -X POST http://localhost:8000/api/v1/admin/rerun-analysis/async \
  -H "Authorization: Bearer admin-token-1"

# poll until status is completed|failed|skipped; completed jobs carry the result
curl -H "Authorization: Bearer admin-token-1" \
  http://localhost:8000/api/v1/admin/jobs/<job_id>
```

A second submission while a run is in flight answers `{"status": "already_running"}`
(keyed process lock) — concurrent duplicate pipeline runs are impossible. If the job
fails, the lock is released automatically; the error string is on the job object.

Both paths: facts are re-normalized, detectors re-run, and **inspector work is
preserved** — findings with human status or feedback are carried forward and marked
superseded, never deleted. Originals and evidence history are untouched.

### Verify DB ↔ storage integrity (read-only probe)

```bash
python scripts/ops/verify_integrity.py          # human-readable, exit 0/1
python scripts/ops/verify_integrity.py --json   # machine-readable
```

Reports: documents/pages checked, missing originals, missing page images, **SHA-256
mismatches** (stored bytes no longer hash to the recorded value — the signature of a
corrupted or partial restore), orphaned storage keys, and audit chain integrity.

### PostgreSQL smoke verification (deployment check)

```bash
# 1. point the app at PostgreSQL (psycopg ships as a core dependency)
export DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/shram_drishti"
# 2. run migrations
cd backend && python -m alembic upgrade head
# 3. boot + verify readiness and a real authenticated call
curl http://localhost:8000/api/v1/health/ready   # {"checks": {"database": "ok", ...}}
curl -H "Authorization: Bearer admin-token-1" http://localhost:8000/api/v1/establishments
```

CI runs exactly this (migrations + `/health/ready` + authenticated call) against a
`postgres:16` service on every push — the `postgres-smoke` job.

## Backup & restore

### What to back up (production)

1. **Database** — `pg_dump` (or `sqlite3 .backup` for the demo DB) on a schedule.
2. **Object storage** — the storage root (originals + page images + artifacts).
   Originals are irreplaceable; everything derived is regenerable from them.
3. **Config** — environment/settings (never secrets in the repo).

### Restore drill (run quarterly)

```bash
# restore DB
psql shram_drishti < backup.sql        # or: copy the .db file back
# restore storage
rsync -a backups/storage/ $STORAGE_PATH/
# verify readiness, audit chain AND DB↔storage cross-references
curl -s localhost:8000/api/v1/health/ready
curl -s -H "Authorization: Bearer auditor-token-1" localhost:8000/api/v1/audit/verify
python scripts/ops/verify_integrity.py
```

Acceptance: readiness OK **and** audit chain verifies (`intact: true`) **and**
`verify_integrity.py` exits 0 (no missing objects, no SHA-256 mismatches, no
orphans). A chain that fails verification means the backup or the DB was tampered
with; a SHA mismatch means the restore was partial/corrupted — investigate, do
not "fix" by re-hashing or overwriting evidence.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Empty priority list / 0 establishments | server started from `backend/` (relative DB path created a fresh DB) | restart uvicorn from repo root |
| `/metrics` 500 | stale process predating a code fix | restart server |
| CORS "Failed to fetch" in dashboard | frontend origin not in `CORS_ORIGINS` | add origin to env, restart backend |
| Image URLs 401 in UI | token missing (localStorage role changed) | re-select role in navbar |
| Alembic "unable to open database file" | relative path + wrong CWD | `ensure_dirs()` runs in `env.py`; run from repo root |
| Fresh bootstrap fails at audit INSERT | migration missing the `seq` column (regenerate if models changed post-migration) | `cd backend && alembic revision --autogenerate` |
| Findings look stale after re-upload | facts not re-normalized | re-run `analyze_establishment` (orchestrator does this first) |
| Async rerun returns `already_running` every time | a previous job's worker died hard (lock leaked) | locks release in a `finally`; if the process is wedged, restart the app — in-memory jobs don't survive restarts anyway |
| App refuses to start in production | startup guard: dev-default/loopback CORS origins or committed demo tokens | set explicit `CORS_ORIGINS` and rotated `DEMO_TOKENS`, or keep `APP_ENV=dev` for local |
| Upload rejected 415/413 | wrong file type (by actual bytes, not extension) or > 25 MB | convert to PNG/JPEG/PDF within the limit; backend re-checks from bytes |

## Monitoring hooks (already in place)

- Structured JSON logs with `request_id`, endpoint, status, duration, actor (where available) — ready for Loki.
- `request.complete` events per request — Prometheus-compatible counters can be derived.
- `GET /api/v1/metrics` for system counters; `GET /api/v1/audit/verify` as a **scheduled integrity probe** (alert if `intact` ever false).
- `scripts/ops/verify_integrity.py` as a **scheduled storage probe** (alert on any non-zero
  violation count or non-zero exit code) — cron it alongside the audit-chain check.
- Background jobs: `GET /api/v1/admin/jobs/{id}` for the latest status of an async
  re-analysis; job failures surface their error string and release the pipeline lock.

## Failure posture

- Detector/OCR failures never lose data: processing runs are versioned; failures mark
  the run and leave prior results current.
- The system degrades to "no finding" rather than inventing one; ungrounded copilot
  questions return "Insufficient verified evidence."
- External AI cannot be enabled by accident (registry guard + startup check).
