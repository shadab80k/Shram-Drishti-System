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

### Full rebuild from scratch

```bash
python scripts/dev/bootstrap.py --reset
```

Wipes DB + generated corpus + artifacts, then: migrations → KB seed → users → corpus
generation → ingest → full analysis (facts → detectors → findings → risk) → ML benchmark
→ evaluation report. Safe to re-run at any time; everything is regenerable.

### Re-run analysis only (new documents arrived)

```bash
curl -X POST http://localhost:8000/api/v1/admin/rerun-analysis \
  -H "Authorization: Bearer admin-token-1"
```

Re-normalizes facts, re-runs detectors, replaces current findings/scores for all
establishments. Originals and evidence history are untouched.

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
# verify
curl -s localhost:8000/api/v1/health/ready
curl -s -H "Authorization: Bearer auditor-token-1" localhost:8000/api/v1/audit/verify
```

Acceptance: readiness OK **and** audit chain verifies (`intact: true`). A restored chain
that fails verification means the backup or the DB was tampered with — investigate, do
not "fix" by re-hashing.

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

## Monitoring hooks (already in place)

- Structured JSON logs with `request_id`, endpoint, status, duration, actor (where available) — ready for Loki.
- `request.complete` events per request — Prometheus-compatible counters can be derived.
- `GET /api/v1/metrics` for system counters; `GET /api/v1/audit/verify` as a **scheduled integrity probe** (alert if `intact` ever false).

## Failure posture

- Detector/OCR failures never lose data: processing runs are versioned; failures mark
  the run and leave prior results current.
- The system degrades to "no finding" rather than inventing one; ungrounded copilot
  questions return "Insufficient verified evidence."
- External AI cannot be enabled by accident (registry guard + startup check).
