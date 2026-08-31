# Government Adoption Roadmap — Shram-Drishti AI

> How this reference implementation becomes a deployable system inside the Shram Suvidha
> ecosystem. This document separates **what is already built** from **what a real
> deployment requires**, and lays out a staged, risk-controlled path from ideathon
> prototype to production pilot.

---

## 1. What exists today (honestly)

| Capability | Status in this repo |
|---|---|
| Document pipeline (ingest, SHA-256, OCR, classification, extraction) | **Built** — runs on synthetic PNG registers; OCR is a mock provider over ground-truth sidecars |
| Cross-document consistency layer | **Built** — normalized establishment facts, wage/attendance/EPF correlation |
| 8 anomaly detectors + IsolationForest | **Built** — recall 1.0 against injected defects |
| Explainable risk scoring | **Built** — deterministic weighted factors, versioned, decomposable |
| Verified-only knowledge base | **Built** — approval workflow, versioning; content is synthetic demo content |
| Evidence chain (page + bbox + text + confidence + hash) | **Built** |
| Inspector dashboard + Copilot + feedback + audit | **Built** |
| Hash-chained tamper-evident audit | **Built** |
| RBAC, masking, rate limiting, request IDs | **Built** (demo tokens, not SSO) |
| Real OCR on real scans | **Not built** — adapter interface ready |
| Real labour-code KB | **Not built** — by design; must come from authorized legal teams |
| Production auth (Parichay SSO), hosting, certifications | **Not built** — roadmap below |

## 2. The one-sentence position

Everything **architectural** is real; everything **data** (documents, law) is synthetic
and swap-ready. The system deliberately refuses to cite unapproved legal content, which
means the path to real usage is a content + integration exercise, not a rewrite.

---

## 3. Phase plan (ideathon → production pilot)

### Phase 0 — Ideathon showcase (now)
- One-command demo (`python scripts/dev/bootstrap.py --reset` → dashboard).
- Evaluation report with reproducible metrics.
- This roadmap as the credibility signal.

### Phase 1 — Real-content shadow mode (≈ 4–6 weeks of focused work)
Goal: run **beside** inspectors on historical, anonymized cases without affecting anyone.
- KB ingestion pipeline for real Labour Code text → **authorized legal team approves
  every requirement** (the approval workflow already exists in code).
- PaddleOCR/Tesseract adapter implementing `OCRProvider`; tuned on sample scans;
  measured (not assumed) accuracy vs. manual reading.
- Parichay SSO (or OIDC) replacing demo tokens; user provisioning.
- PostgreSQL + object storage swap (`DATABASE_URL`, `STORAGE_MODE`).
- Shadow-mode metric: does the system's priority list match what experienced
  inspectors would have inspected first? Disagreement analysis is the gold.

### Phase 2 — Compliance & security clearance (parallel with Phase 1)
- **CERT-In empanelled VAPT** on the deployed system.
- **STQC audit** as applicable for government deployment.
- **DPDP Act compliance pack**: purpose limitation, data-retention schedule,
  consent/notice surfaces, breach-response runbook.
- Hosting on **Meghraj (NIC cloud)** or state data centre; network per CISO guidelines.
- Security clearances for operator roles; audit-log export reviewed by the auditor role.

### Phase 3 — Randomized pilot with a measurable hit-rate (1–2 quarters)
- One region, N inspectors, randomized assignment: inspectors work **with** the tool on
  a treatment set and without on a control set.
- Primary metric: **inspection hit-rate** (verifiable findings per inspection) and
  time-to-triage; secondary: false-alarm burden (dismissal rate), inspector trust
  (feedback `is_accurate` flag already captured).
- Lexicon discipline in reports continues — "potential gap", never "violation".
- Exit criteria agreed **before** the pilot starts, so success is not negotiable after.

### Phase 4 — Integration with the Shram Suvidha ecosystem
- SSO/identity: Parichay.
- Data: establishment registry look-ups; Shram Suvidha portal filing hooks.
- Publishing: SSP (Single Sign-On) integration for inspector-facing launch;
  GeM procurement path for scale-up.
- Optional: nightly batch re-analysis; queue moves in-process → Redis/Celery
  (interface already identical).

### Phase 5 — Scale & sustained operation
- K8s deployment (manifests stubbed in `infra/`), monitoring (Prometheus/Grafana/Loki
  hooks already structured logging-ready), backup/restore drills from the runbook.
- KB version governance: change requests, legal review, effective dating (model exists).
- Drift monitoring: input/OCR-quality and finding-mix dashboards; threshold re-tuning
  via versioned config only — never silent.

---

## 4. Technical swap table (demo → production)

| Layer | Now | Production | Effort |
|---|---|---|---|
| OCR | MockOCRProvider over sidecars | PaddleOCR/Tesseract `OCRProvider` impl | adapter + tuning |
| LLM/embeddings (Copilot) | deterministic mock | Ollama/local model behind `LLMProvider` | adapter; external stays opt-in |
| KB content | synthetic demo KB | real codes, expert-approved | content + governance |
| DB | SQLite | PostgreSQL | env var |
| Storage | local FS | MinIO/S3 | env var + adapter exists |
| Queue | in-process | Redis/Celery | same task interface |
| Auth | demo tokens | Parichay/OIDC | security.py token source |
| Frontend hosting | dev server | Vercel/NIC hosting | build & deploy |

## 5. AI-governance and legal positioning

- The system is **decision-support**. It never imposes penalties, never declares guilt,
  and preserves natural justice: findings are "potential gaps requiring verification",
  the inspector decides, and the evidence chain supports both the inspector and the employer.
- Explainability is structural, not cosmetic: a score decomposes into factors that
  reference findings, which reference evidence, which reference immutable documents.
- **No hallucinated law**: unapproved content cannot be cited; the system's answer to
  a missing source is "No verified source found."
- Human-in-the-loop records (decision, note, reviewer, timestamp) are first-class rows,
  and every state change is hash-chained into the audit trail.

## 6. Risks & mitigations

| Risk | Mitigation |
|---|---|
| OCR errors on poor scans drive false findings | confidence gating (arith checks gated at ≥0.85), OCR caveat on weak-confidence results, per-finding confidence surfaced |
| Over-reliance / automation bias | verification-first UI, AI-boundary notes on every finding, score framed as priority |
| Legal content drift | versioned KB, approval workflow, effective dating |
| Score weight disputes | weights are versioned config; every score stores its factor decomposition and version |
| Privacy breach | synthetic dev data, masking, RBAC, retention policy, audit on access |
| Evaluation overfitting to the synthetic corpus | Phase-3 randomized pilot is the true test; corpus metrics are labelled as corpus properties |

## 7. What would make us walk away

Intellectual honesty cuts both ways: if the pilot shows no hit-rate improvement or
inspector trust does not grow, the recommendation should be to stop, not to scale.
The pilot exit criteria exist precisely so this decision can be made on evidence.
