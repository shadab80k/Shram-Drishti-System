# Portfolio & Interview Kit — Shram-Drishti AI

## Resume bullets (pick 2–3, quantify)

- Built **Shram-Drishti AI**, an end-to-end explainable AI platform for labour-law
  compliance inspection (FastAPI · SQLAlchemy · PostgreSQL-ready SQLite · Next.js 14 ·
  scikit-learn): synthetic-corpus generation → OCR-style document pipeline →
  cross-document consistency layer → 8 deterministic anomaly detectors + IsolationForest →
  weighted-factor risk scoring → inspector dashboard with hash-chained audit trail.
- Designed a **ground-truth-labelled synthetic corpus** (80 establishments / 601 PNG
  register documents) where every anomaly is injected deliberately, making detector
  evaluation exact: **micro-F1 0.977 (P 0.955 / R 1.000)** across all 8 defect types,
  document classification accuracy **99.3%**, risk-ranking **ROC-AUC 1.0** on the
  any-defect task — all reproducible from a single command.
- Implemented an **explainable risk engine** (deterministic weighted factors, versioned
  config) with full factor→finding→evidence→document provenance, and benchmarked it
  against a GradientBoosting model (5-fold CV, SHAP global importance) — choosing the
  auditable deterministic path as the production scorer and keeping ML as a benchmark.
- Engineered a **tamper-evident audit chain** (SHA-256 hash-chained event log with
  monotonic sequence numbers, chain-verification endpoint, and every event correlated
  to its HTTP request ID), RBAC with 5 roles, **PII masking at the API boundary while
  stored evidence stays byte-identical** (test-proven separation), and a
  provider-abstraction AI layer where **external AI is disabled by default and
  fail-closed by a startup guard**.
- Delivered with production discipline: **131 backend + 39 frontend tests**, ruff +
  mypy clean, Alembic migrations **verified against real PostgreSQL (CI smoke job)**,
  browser document upload with magic-byte validation and idempotent SHA-256 dedupe,
  background analysis with keyed locks (in-process runner, no Redis/Celery — ADR'd),
  a DB↔storage integrity-verification CLI for restore drills, structured JSON logging
  with request IDs, one-command bootstrap, reproducible evaluation harness with
  charts, ADRs, and an honest government-adoption roadmap.

## 2-minute pitch

> Labour inspectors in India are outnumbered by establishments, so inspections are
> untargeted and documents are checked by eye. Shram-Drishti AI is a decision-support
> platform that reads employer registers — wage, attendance, EPF, licence — OCRs them,
> and normalizes them into one establishment-level fact view. On top of that, eight
> deterministic detectors and an unsupervised pattern model cross-check the documents
> against each other, and every finding carries page-level, bbox-highlighted evidence
> and — when it exists — a citation to an approved knowledge-base requirement. An
> explainable risk score then ranks establishments for inspection priority; it's fully
> decomposable, so "why 86?" is a list of named factors, not a model's mood. The
> inspector verifies, decides, and that decision goes into a hash-chained audit log.
>
> Because there's no public labelled data for Indian labour registers, I generated a
> synthetic corpus where every defect is injected on purpose — which makes evaluation
> exact rather than estimated: every injected defect is caught, micro-F1 0.977, and the
> risk ranking separates defective from clean establishments with ROC-AUC 1.0 on this
> corpus. The system runs fully offline — external AI is disabled at the registry level —
> and the knowledge base is clearly synthetic: the system refuses to cite anything
> unapproved and answers "No verified source found" instead of hallucinating. The
> architecture is swap-ready for real OCR, real law text, PostgreSQL, Redis and SSO —
> that path is documented in the adoption roadmap.

## Expected interview questions & strong answers

**Q: Your metrics are on synthetic data — are they meaningful?**
A: Two honest readings. First, recall 1.0 says the detectors implement the checks
correctly against a labelled universe — it validates the logic, not real-world OCR noise.
Second, the corpus deliberately includes a noisy-OCR tier, so OCR-quality effects are
measured, not assumed (arithmetic checks gate on per-row confidence ≥ 0.85; the
pattern model's hits on that tier carry an explicit OCR caveat). The real-world claim
is intentionally deferred to a randomized pilot — that's in the roadmap.

**Q: Why a deterministic scorer instead of ML?**
A: Requirements. A government risk score must survive an audit and be explainable to the
establishment: every point must trace to a finding with evidence. A GBM probability
can't do that narrative work. I kept the ML path as a benchmark with SHAP to prove the
feature store carries signal (CV ROC-AUC 1.0 — with the honest caveat the label is
derivable from features on this corpus), while the production path stays decomposable.

**Q: How do you prevent legal hallucination?**
A: Structurally, not by prompt discipline. Findings can only reference requirements with
approval_status='approved' in the KB; the copilot assembles answers from stored findings
and approved KB rows only, and returns "Insufficient verified evidence." otherwise.
The demo KB is labelled synthetic in every citation — you can see it in the dashboard.

**Q: What's the hardest bug you hit?**
A: The hash-chained audit log verifying at write-time but failing after a read-back —
SQLite returns naive datetimes, so including created_at in the hash payload made the
chain unverifiable. Fix: exclude timestamps from the payload, add an explicit monotonic
`seq` column as the chain position, order by seq. The tamper-detection test now performs
a real row edit and watches the chain break.

**Q: What would you do with real data next?**
A: Phase 1 of the roadmap: PaddleOCR adapter behind the existing `OCRProvider`
interface, real KB ingestion through the existing approval workflow, Parichay SSO,
PostgreSQL — then a randomized shadow-mode pilot where the metric is agreement with
experienced inspectors' prioritization and inspection hit-rate, not corpus metrics.

**Q: Why SQLite in the repo?**
A: Zero-friction demo — reviewers run one command. Everything is SQLAlchemy 2 +
Alembic batch-mode compatible, so PostgreSQL is an env var away; migrations run on both.

## Demo choreography (5 minutes, live)

1. `python scripts/dev/bootstrap.py --reset` already ran → open dashboard.
2. Overview: 80 establishments, 518 findings, charts — note "inspection priority, not guilt".
3. EST-0005: factor decomposition (`+75 cross-doc, +28.6 missing-doc`).
4. Finding "E002 absent from wage register": evidence bbox on the actual page, REQ-WR-01
   citation with synthetic-KB disclaimer, suggested verification.
5. Record a decision → review history + status change.
6. Auditor role → Audit Trail → "Chain intact" → `/audit/verify` output.
7. Copilot: "Why was this establishment flagged?" → grounded decomposition.
8. Evaluation report + charts (`evaluation/reports/`).
