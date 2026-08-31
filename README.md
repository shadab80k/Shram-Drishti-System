# Shram-Drishti AI

**Explainable AI for Smarter Labour Compliance & Risk-Based Inspection**

> Shram-Drishti ("labour vision") — AI decision-support for labour-code compliance inspection under the Shram Suvidha ecosystem (PS-05). It does **not** replace the labour inspector; it makes the inspector faster, evidence-grounded, and able to prioritize high-risk cases with an **auditable chain from document → evidence → requirement → finding → risk → human decision**.

![Python](https://img.shields.io/badge/python-3.13-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-0.118-green) ![Next.js](https://img.shields.io/badge/Next.js-14-black) ![License](https://img.shields.io/badge/status-reference--implementation-orange) ![External AI](https://img.shields.io/badge/external%20AI-disabled-red)

---

## What is this?

A complete, end-to-end **AI-driven smart inspection system** for labour-code compliance:

```
Synthetic employer documents (PNG registers + ground-truth sidecars)
   → document pipeline (SHA-256 ingest → OCR → classification → field/table extraction)
   → establishment-level normalized facts (cross-document layer)
   → verified knowledge base (approved requirements only)
   → deterministic rule engine + 8 anomaly detectors + IsolationForest pattern model
   → explainable, weighted-factor risk score (inspection priority)
   → findings with page-level, bbox-highlighted evidence
   → inspector dashboard (verification-first workflow)
   → hash-chained, tamper-evident audit trail
   → reproducible evaluation harness (P/R/F1, ROC-AUC, SHAP)
```

### Honest positioning

This repository is a **production-architected reference implementation**: the architecture, APIs, workflows, security controls and audit chain are real; the documents and the labour-law knowledge base are **synthetic demo content** (clearly labelled as such, and the system refuses to cite anything unapproved). Every layer is swap-ready for real data — via configuration and content, not a rewrite. See [docs/GOVT_ADOPTION_ROADMAP.md](docs/GOVT_ADOPTION_ROADMAP.md).

### Non-negotiable product rules (enforced in code + tests)

| Rule | How it is enforced |
|---|---|
| No external AI API | `AI_MODE=mock`, `EXTERNAL_AI_ENABLED=false`; provider registry **refuses** to construct external providers; startup guard fails closed |
| Evidence first | Every finding links evidence rows (document, page, bbox, extracted text, confidence, SHA-256); extraction keeps per-cell provenance |
| No hallucinated law | Only `approved` KB requirements can be cited; otherwise the system reports *"No verified source found."* |
| Human-in-the-loop | AI never finalizes a decision; findings stay "potential gap requiring verification" until an inspector acts; all decisions are audit-logged |
| Score ≠ guilt | Risk score is framed everywhere as **inspection priority**, with full factor decomposition |
| Privacy by design | 100% synthetic data; regex masking for Aadhaar/PAN/UAN/phone/bank; RBAC; hash-chained audit logs |

---

## Quickstart (one command demo)

```bash
# 1. create a venv and install
python -m venv .venv
.venv/Scripts/activate          # Windows  (source .venv/bin/activate on Linux/macOS)
pip install -e ".[dev]"

# 2. migrate + seed + generate synthetic corpus + run full pipeline + train ML + evaluate
python scripts/dev/bootstrap.py --reset
```

That single command produces a fully populated system (~7 min on a laptop):
80 establishments · 601 documents · 518 findings · 80 risk scores · evaluation report with charts.

```bash
# 3. run everything with one double-click (Windows)
scripts\dev\start_demo.bat                 # starts API :8000 + dashboard :3000

#    or start them manually:
#    python -m uvicorn app.main:app --port 8000     (from repo root)
#    cd frontend && npm install && npm run dev      # http://localhost:3000
```

Demo sign-in (RBAC roles are switchable in the navbar): `inspector-token-1`, `supervisor-token-1`, `auditor-token-1`, `kbadmin-token-1`, `admin-token-1`.

### The demo script (2 minutes)

1. **Overview** — KPIs, findings by type/severity, top inspection priorities.
2. Open **EST-0005** (CRITICAL) — see *Why flagged*: `Cross Doc Mismatch +75 · Missing Document +28.6 · Pattern anomaly +4.0`.
3. Open finding **"Employee E002 absent from wage register"** — the full verification-first contract:
   what was detected → evidence (bbox highlighted on the actual document page) → verified requirement (REQ-WR-01, synthetic KB, cited with disclaimer) → suggested verification → **Inspector decision**.
4. Record a decision with a note — the finding flips to *verified*, a review-history entry appears, and a **hash-chained audit event** is appended.
5. Switch the navbar role to **Auditor** → **Audit Trail** → chain intact (2 entries, `GENESIS → … → …`).
6. Ask the **Copilot**: *"Why was this establishment flagged?"* — grounded, decomposed answer, never a legal claim.

---

## Evaluation (hard, reproducible metrics)

`python scripts/eval/run_evaluation.py` regenerates `evaluation/reports/` (metrics.json, report.md, PNG charts):

| Metric | Result |
|---|---|
| Detector micro **F1** (label-side recall + finding-side precision) | **0.977** (P = 0.955, R = 1.000) |
| Per-detector recall (all 8 ground-truth defect types) | **1.000** — every injected defect caught |
| Document classification accuracy | 0.993 (597/601) |
| Extraction header-recovery rate / mean OCR confidence | 0.989 / 0.964 |
| Deterministic risk **ROC-AUC** (any-defect task, 61 positives) | **1.000** |
| Deterministic risk ROC-AUC (high-risk tier task) | 0.776 · recall@0.5 = 1.0 |
| ML benchmark (GradientBoosting, 5-fold CV) | ROC-AUC = 1.000 (in-sample task is easy — honest note: the label is derivable from features) |
| Pattern anomaly (unsupervised) | 7/7 flags on the noisy-OCR tier — reported honestly with OCR-quality caveat, low risk weight |

Every number above is regenerated by one script from a seeded corpus; nothing is hand-entered.

**Why two models?** The deterministic weighted-factor engine is the *production path* (auditable, gov-safe, every point traceable to a finding). The GradientBoosting benchmark exists to measure whether the feature store carries discriminative signal (it does), and ships with a model card + experiment log (`data/models/`, MLflow-lite discipline, zero extra deps).

---

## Architecture (short version)

```
backend/app
├── core/            config · structlog JSON logging + request IDs · error envelope
│   └── providers/    LLM/OCR/Classifier/Extraction/Embedding/AnomalyModel interfaces
│                    + deterministic Mock implementations + external-mode guard
├── models/          20+ SQLAlchemy models (Establishment, Document, Page, Evidence,
│                    NormalizedFact, KB sources/requirements/rules, Finding, RiskScore/
│                    RiskFactor, InspectorFeedback, hash-chained AuditLog, User/Role…)
├── services/
│   ├── documents/   ingest (SHA-256, immutable storage) · OCR · classification ·
│   │                extraction · normalization · synthetic corpus generator · orchestrator
│   ├── knowledge_base/  approved-only content, versions, retrieval, seed content
│   ├── compliance/  deterministic rule engine (rules-v1)
│   ├── anomaly/     8 detectors + feature store (~40 features) + IsolationForest
│   ├── risk/        explainable weighted-factor engine (risk-v1) + ML benchmark + SHAP
│   ├── copilot/     grounded deterministic Q&A (answers from evidence + KB only)
│   ├── feedback/    finding status machine (new→under_review→verified/dismissed/resolved)
│   ├── audit/       hash-chained tamper-evident event log + chain verification
│   └── storage/     ObjectStorage abstraction (local FS now, MinIO/S3 later)
├── api/v1/          health · establishments · findings · documents · evidence · risk ·
│                    knowledge-base · copilot · audit · admin  (/docs OpenAPI)
└── security.py      RBAC (inspector/supervisor/auditor/kb_admin/admin) + demo tokens
```

Full detail with diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Key decisions in [docs/adrs/](docs/adrs/).

---

## Demo vs production — the swap table

| Layer | Demo (this repo) | Production swap | Change required |
|---|---|---|---|
| Documents | PIL-rendered synthetic registers + GT sidecars | real employer uploads | none in code — pipeline is input-agnostic |
| OCR | MockOCRProvider (sidecar + noise) | PaddleOCR/Tesseract adapter | implement `OCRProvider`, set `OCR_MODE` |
| LLM / embeddings | deterministic mocks | Ollama / local model | implement provider; external stays opt-in |
| Knowledge base | synthetic demo KB (labelled) | real Labour Codes, expert-approved | KB ingestion + approval workflow (exists) |
| Database | SQLite (zero-setup default) | PostgreSQL | set `DATABASE_URL` |
| Queue | in-process task runner | Redis + Celery/RQ | same task interface |
| Storage | local filesystem | MinIO/S3 | set `STORAGE_MODE` (adapter exists) |
| Auth | demo tokens | Parichay SSO / OIDC | replace `security.py` token source |
| Risk model | deterministic weighted factors | same, weights tuned by state | config, versioned |

---

## Testing & quality gates

```bash
pytest                       # 51 tests: unit + integration + e2e golden flow
ruff check .                 # lint (clean)
mypy backend                 # type check (clean, 73 files)
cd frontend && npm run build  # Next.js production build (clean)
```

CI (GitHub Actions): ruff + mypy + pytest on Python 3.13, plus a frontend build job.

## Repository map

```
backend/          FastAPI app, models, services, alembic migrations, tests
frontend/         Next.js 14 + TypeScript + Tailwind + Recharts inspector dashboard
scripts/dev/      bootstrap.py (one-command demo), reset utilities
scripts/eval/     run_evaluation.py (P/R/F1, ROC-AUC, charts, report)
data/             generated at runtime (git-ignored): corpus, SQLite DB, models
evaluation/       reports output (metrics.json, report.md, PNG charts)
docs/             architecture, ADRs, runbooks, govt-adoption roadmap, portfolio kit
infra/docker/     Dockerfiles + docker-compose (optional — dev needs no Docker)
notebooks/        EDA + evaluation walkthrough (Jupyter)
```

## Security & responsible-AI docs

- [SECURITY.md](SECURITY.md) — threat model, controls, data-handling rules
- [docs/GOVT_ADOPTION_ROADMAP.md](docs/GOVT_ADOPTION_ROADMAP.md) — 5-phase government adoption path, CERT-In/STQC/DPDP notes, Meghraj hosting, Shram Suvidha/SSP integration
- [docs/runbooks/OPERATIONS.md](docs/runbooks/OPERATIONS.md) — backup/restore, re-analysis, troubleshooting

## License / status

Reference implementation for the PS-05 ideathon scope. Synthetic data only. Not legal advice; not government statute text.
