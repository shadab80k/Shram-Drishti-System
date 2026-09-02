# Architecture — Shram-Drishti AI

## 1. Guiding constraints (from AGENTS.md)

1. **Decision-support, never decision-maker** — the inspector finalizes everything.
2. **Evidence-first** — no compliance conclusion without a traceable evidence path.
3. **Verified-law-only** — only approved KB content may be cited; never fabricate a clause.
4. **No external AI during development** — provider abstraction, deterministic mocks, external modes fail closed.
5. **Local-first** — day-to-day dev needs no Docker, Redis, MinIO or LLM API.
6. **Modular monolith first** — microservices are a later optimization, not a starting point.

## 2. System flow

```mermaid
flowchart TB
    subgraph Inspector["Inspector / Admin"]
        UI["Next.js Dashboard<br/>(+ document upload UI)"]
    end
    subgraph Backend["FastAPI backend"]
        API["/api/v1 routers + RBAC + rate limit<br/>+ security headers + request IDs"]
        TASKS["TaskRunner<br/>(keyed locks + job registry)"]
        DI["Document Intelligence<br/>(ingest → OCR → classify → extract)"]
        NORM["Normalization layer<br/>(establishment-level facts)"]
        CI["Compliance Intelligence<br/>(verified KB + rule engine)"]
        AN["Anomaly Detection<br/>(8 detectors + IsolationForest)"]
        RISK["Risk Scoring<br/>(explainable weighted factors)"]
        COPILOT["Copilot<br/>(grounded Q&A)"]
        FB["Feedback + Audit<br/>(status machine + hash chain)"]
    end
    DB[("SQLite / PostgreSQL<br/>+ Alembic")]
    STORE[("Object storage<br/>(local FS / MinIO)"]

    UI --> API
    API --> TASKS --> DI
    API --> DI
    DI --> NORM --> AN
    NORM --> CI
    CI --> AN --> RISK
    DI --> STORE
    API --> COPILOT
    API --> FB
    DI --> DB
    AN --> DB
    RISK --> DB
    FB --> DB
```

## 3. Document intelligence pipeline

Two entry paths feed the same pipeline (no duplicated logic):

- **Browser upload** — `POST /api/v1/documents/upload` (multipart, admin-only via the
  `documents.upload` permission). Magic-byte MIME sniffing (PNG/JPEG/PDF signatures —
  the declared Content-Type is never trusted), 25 MB cap (`413`), empty/invalid
  (`415`/`422`), idempotency by `establishment_id + SHA-256` (identical file → `200`
  `duplicate: true`, the original is returned, nothing double-stored). Every upload
  writes a hash-chained audit event carrying the live request ID.
- **Synthetic corpus bootstrap** — generated PNG registers + GT sidecars ingested by
  `scripts/dev/bootstrap.py` through the same `ingest_document`/`process_document`.

```
upload → validate (magic bytes + size) → SHA-256 → immutable storage (write-once)
→ page registration → OCR (MockOCRProvider over golden sidecars, deterministic noise per tier)
→ classification (keyword-scoring provider, confidence)
→ structure detection + field/table extraction (per-cell evidence + confidence + bbox)
→ normalization (establishment-level facts)
```

**Evidence model** — evidence is a first-class domain object:

```
Document (sha256, immutable)
 └── DocumentPage (image key, OCR confidence)
      └── Evidence (page, bbox, extracted text, confidence, doc sha256)
            kind: ocr_line (full row geometry)
                | table_cell (column slice of the source row bbox)
           └── used by Finding via FindingEvidence (reason)
```

**Per-cell bbox provenance** — the OCR result's row bounding boxes are retained per
page; each extracted table cell's bbox is a horizontal slice of its source row
(`_cell_bbox`). Regression tests assert that adjacent cells on a row exactly tile the
row geometry, that extracted fields carry the same geometry, and that **no bbox is
fabricated** when the source line has no geometry (honest `null`). Re-processing creates
a new **versioned ProcessingRun**; originals and prior evidence are never overwritten.

**Re-analysis preserves human work** — when analysis re-runs, findings that carry
inspector status (≠ `new`) or any `InspectorFeedback` row are **carried forward and
marked superseded**, never deleted; only untouched auto-findings are replaced. Each
establishment commits in its own transaction, so one failing establishment cannot
corrupt the batch.

## 4. Cross-document layer (the differentiator)

Every document is normalized into `NormalizedFact` rows keyed
`establishment_id + metric + period` (e.g. `emp:E003:days_paid`, `epf_wage_base`),
built from per-row cells that carry their own evidence IDs and OCR confidence.
Detectors consume **facts, not PDFs** — which is what makes wage-vs-attendance-vs-EPF
consistency checking tractable and testable.

## 5. Compliance intelligence

```
LabourCodeSource → ComplianceRequirement → ComplianceRule (versioned, declarative config)
approval workflow: only approval_status='approved' can back a finding
```

Rules are data (`rule_type + config_json + severity`), evaluated deterministically
(presence, numeric/date relations, cross-doc roster, duplicates, recurrence).
No rule is an LLM prompt. Retrieval is keyword/TF-IDF-ish local search now, pgvector-ready later.

## 6. Anomaly detection

| Detector | Type | Ground-truth recall (this corpus) |
|---|---|---|
| missing_field | deterministic | 1.0 |
| missing_document | deterministic | 1.0 |
| cross_doc_mismatch (days, EPF base, roster) | deterministic | 1.0 |
| duplicate_record | deterministic | 1.0 |
| date_inconsistency | deterministic | 1.0 |
| numeric_inconsistency (arith check, confidence-gated) | deterministic | 1.0 |
| repeated_issue (recurrence signal) | deterministic | 1.0 |
| pattern_anomaly | IsolationForest on scaled curated features | 7/7 noisy-OCR tier (reported honestly, low weight, OCR caveat) |

Feature store: ~40 engineered establishment-level features (missing-doc counts, mismatch counts,
wage dispersion/Gini/trend, EPF gap %, recurrence streaks, OCR-confidence stats).

## 7. Risk scoring (risk-v1)

```
score = Σ over findings: severity_points × type_weight × confidence_band
        + unsupervised pattern contribution (small, capped)
        − nothing hidden; every point maps to finding IDs
priority bands: CRITICAL ≥75 · HIGH ≥55 · MEDIUM ≥35 · LOW <35
```

Outputs: score, priority, score_version, factor list (key/label/points/weight/raw_value/finding_ids),
explanation text, recommended next step. Weights live in versioned config; semantics never change silently.

An ML benchmark (GradientBoosting + SHAP, 5-fold CV) exists **only** to benchmark the feature store
against the deterministic path; it is never the official scorer.

## 8. Copilot

Intent routing over: why-flagged / evidence / inconsistencies / next-steps / summary / requirement.
Answers are assembled **only** from stored findings, factors and approved KB rows.
When grounding is insufficient → `"Insufficient verified evidence."` — no hallucination path exists.

## 9. Security & governance

- RBAC: inspector, supervisor, auditor, kb_admin, admin — permission matrix in
  `security/rbac.py`, enforced per-endpoint via `require_permission`. Demo tokens are
  **env-rotatable** (`DEMO_TOKENS`, order: inspector→admin); production startup
  refuses the committed defaults and warns on rotated ones (SSO still required for
  real use).
- Security response headers on every response (including error envelopes):
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
  no-referrer`, `CSP default-src 'none'`, HSTS in production only.
- Hash-chained audit log: each row stores `prev_hash` and `sha256(prev_hash, seq, actor, action, resource, status, request_id, metadata)`;
  `GET /audit/verify` walks the chain and reports breaks. Timestamps are deliberately excluded
  from the hash payload (SQLite tz round-trip instability); the monotonic `seq` column is the chain position.
  **Every audit event generated by routers/services carries the live request ID**
  (from the `X-Request-ID` middleware context) — never a placeholder.
- Sensitive-field masking (Aadhaar/PAN/UAN/phone/bank) is applied **at the API
  presentation boundary** (`GET /evidence/{id}`, document evidence lists, finding
  detail evidence): responses are masked and annotated `masked: true`, while the
  stored evidence rows stay **byte-identical** for provenance (tests prove the
  separation). See ADR-0007.
- In-process fixed-window rate limiting per token with an expiry sweep that keeps the
  token→hits map bounded.
- Production config guard: `APP_ENV=production` refuses wildcard/loopback/dev-default
  CORS origins and committed demo tokens at startup.
- Structured JSON logs with request IDs; document contents never logged.

## 9a. Background jobs: TaskRunner (B-2)

`app/tasks/runner.py` — an in-process runner with **keyed, non-reentrant locks** and a
job registry. Deliberately Redis/Celery-free (ADR-0005):

```
submit(fn, key, background=True)
  → job id returned immediately (202)
  → worker pool executes fn under acquire_lock(key)
  → duplicate key while held  ⇒ job status "skipped" (or "already_running" fast-path)
  → statuses: queued → running → completed | failed | skipped
  → failures release the lock (key remains runnable)
background=False  ⇒ inline execution (existing synchronous behaviour preserved)
```

Endpoints: `POST /admin/rerun-analysis/async` (202 + job_id; worker thread uses its
own DB session; per-establishment transactions unchanged), `GET /admin/jobs/{job_id}`.
The legacy synchronous `POST /admin/rerun-analysis` is untouched. The app lifespan
disposes the runner on shutdown. A Redis/Celery adapter would implement the same
`submit/get_job` surface without callers noticing.

## 9b. Database & storage integrity

- **PostgreSQL path** (D-1): SQLite default is zero-setup; PostgreSQL is `DATABASE_URL`
  away (`psycopg` is a real dependency). Verified on an actual PostgreSQL 18.4
  cluster — Alembic `upgrade head` (25 tables), app boot, `/health/ready`
  `{database: ok}`, authenticated API — and re-proven in CI by the `postgres-smoke`
  job on every push (postgres:16 service). Migrations are batch-mode, so one set of
  migrations runs on both engines.
- **Integrity verification** (D-2): `app/services/storage/integrity.py` +
  `scripts/ops/verify_integrity.py` (read-only). Cross-checks every DB document/page
  reference against the object store: missing originals, missing page images,
  **SHA-256 mismatches** (catches corrupted/partial restores), orphaned keys (golden
  `*.gt.json` sidecars are recognized as known auxiliary objects), plus the audit
  hash chain. Exit code 0/1 for scripted restore drills; `--json` for machines.

## 10. Frontend

Next.js 14 App Router, TypeScript, Tailwind, Recharts. Left-sidebar workspace shell with
shimmer skeleton loading and animated page transitions, role
switcher (demo RBAC). Pages: Overview, Establishments (+detail with factor decomposition,
cross-doc facts, Copilot), Findings (+verification-first detail with bbox evidence viewer,
requirement panel, decision form, review history), **Documents (list + drag-&-drop upload
panel with client-side magic-byte/size guards, duplicate + 413/415/422/403/network error
states — upload action visible only to roles holding `documents.upload`; the backend 403
stays authoritative)**, document detail viewer (processing runs, tables, page images),
KB browser, Audit trail with live chain verification. Covered by 39 vitest +
testing-library tests (api client error paths, UI components, page smoke/error states,
upload workflow).

## 11. Trade-offs

| Decision | Alternative | Why this |
|---|---|---|
| Modular monolith | Microservices | team size, iteration speed; module boundaries keep extraction possible |
| SQLite default | PG-only | zero-setup demo; PG is one env var away, verified by real-cluster smoke + CI (ADR-0006) |
| Deterministic primary scorer | ML-only scorer | auditability + gov-safe explainability; ML kept as benchmark |
| Mock providers | Real OCR/LLM now | offline-first constraint; adapter interfaces make swap a config change |
| Hash chain in DB table | External blockchain | right tool size; tamper-evidence is the requirement, not decentralization |
| In-process TaskRunner + keyed locks | Redis/Celery now | no new infra for a single-process deployment; same submit/poll interface when the swap is justified (ADR-0005) |
| Mask at API boundary, keep raw evidence | Mask at ingest | provenance needs byte-exact originals; presentation masking is test-provably separate (ADR-0007) |

Detailed decision records: [adrs/](adrs/) — ADR-0001 provider abstraction/no external AI ·
ADR-0002 deterministic primary scorer · ADR-0003 hash-chained audit log · ADR-0004 synthetic
corpus with ground truth · ADR-0005 in-process TaskRunner · ADR-0006 PostgreSQL verification
path · ADR-0007 API-boundary masking vs immutable evidence.
