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
        UI["Next.js Dashboard"]
    end
    subgraph Backend["FastAPI backend"]
        API["/api/v1 routers + RBAC + rate limit + request IDs"]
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
    API --> DI --> NORM --> AN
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

```
upload → validate → SHA-256 → immutable storage → page registration
→ OCR (MockOCRProvider over golden sidecars, deterministic noise per tier)
→ classification (keyword-scoring provider, confidence)
→ structure detection + field/table extraction (per-cell evidence + confidence)
→ normalization (establishment-level facts)
```

**Evidence model** — evidence is a first-class domain object:

```
Document (sha256, immutable)
 └── DocumentPage (image key, OCR confidence)
      └── Evidence (page, bbox, extracted text, confidence, doc sha256)
           └── used by Finding via FindingEvidence (reason)
```

Re-processing creates a new **versioned ProcessingRun**; originals and prior evidence are never overwritten.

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

- RBAC: inspector, supervisor, auditor, kb_admin, admin — permission matrix in `security.py`,
  enforced per-endpoint via `require_permission`.
- Hash-chained audit log: each row stores `prev_hash` and `sha256(prev_hash, seq, actor, action, resource, status, request_id, metadata)`;
  `GET /audit/verify` walks the chain and reports breaks. Timestamps are deliberately excluded
  from the hash payload (SQLite tz round-trip instability); the monotonic `seq` column is the chain position.
- Sensitive-field masking (Aadhaar/PAN/UAN/phone/bank) in `core/masking.py`.
- In-process fixed-window rate limiting per token; demo tokens documented as demo-only.
- Structured JSON logs with request IDs; document contents never logged.

## 10. Frontend

Next.js 14 App Router, TypeScript, Tailwind, Recharts. Dark gov-tech theme, Devanagari tagline,
role switcher (demo RBAC). Pages: Overview, Establishments (+detail with factor decomposition,
cross-doc facts, Copilot), Findings (+verification-first detail with bbox evidence viewer,
requirement panel, decision form, review history), Documents viewer (runs/tables/page images),
KB browser, Audit trail with live chain verification.

## 11. Trade-offs

| Decision | Alternative | Why this |
|---|---|---|
| Modular monolith | Microservices | team size, iteration speed; module boundaries keep extraction possible |
| SQLite default | PG-only | zero-setup demo; PG is one env var away and migrations are batch-mode compatible |
| Deterministic primary scorer | ML-only scorer | auditability + gov-safe explainability; ML kept as benchmark |
| Mock providers | Real OCR/LLM now | offline-first constraint; adapter interfaces make swap a config change |
| Hash chain in DB table | External blockchain | right tool size; tamper-evidence is the requirement, not decentralization |
