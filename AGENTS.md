# AGENTS.md — Shram-Drishti AI

## 0. Project Mission

Build **Shram-Drishti AI** as a production-ready, explainable, evidence-grounded decision-support platform for labour-code compliance inspection for the Shram Suvidha ecosystem.

Tagline:

> **Explainable AI for Smarter Labour Compliance & Risk-Based Inspection**

The system is an **AI decision-support system, not an AI decision-maker**.

It must help inspectors:
- ingest and understand employer/establishment documents,
- identify potential compliance gaps, anomalies, inconsistencies and missing information,
- map findings to an approved labour-code knowledge base,
- preserve page/field-level evidence,
- calculate explainable inspection-priority risk scores,
- generate actionable reports,
- support human verification and auditability.

It must **never independently declare legal guilt, impose penalties, or make the final legal decision**.

---

# 1. Source of Truth and Product Context

The project targets **PS-05 – AI-Driven Smart Inspection System for Labour Code Compliance for Shram Suvidha Portal**.

The ideathon emphasizes:
- relevance to the problem statement,
- innovation and originality,
- feasibility and implementability,
- impact potential,
- UX/accessibility,
- data security/privacy,
- sustainability/long-term value,
- clarity of presentation.

The solution should therefore prioritize practical government deployment, measurable impact, explainability, feasibility, privacy/security and originality over generic AI buzzwords.

The core concept from the ideation material is:

Employer/Establishment Documents
→ OCR + Document Understanding
→ Document Classification
→ Verified Labour Code Knowledge Base
→ Evidence Extraction
→ Compliance Rule Mapping
→ Anomaly / Gap Detection
→ Risk Scoring
→ Explainable Risk Report
→ Inspector Dashboard

Core modules:
1. Document Intelligence
2. Compliance Intelligence / Knowledge Base
3. Anomaly Detection
4. Predictive & Explainable Risk Scoring
5. Inspector Copilot / Dashboard

For every finding, the product should answer:
1. What was detected?
2. Where was it detected?
3. Which compliance requirement does it relate to?
4. What evidence supports it?
5. How serious is the risk?
6. What action or verification is suggested?

Risk score means **inspection priority**, not legal guilt.

---

# 2. Critical Development Constraint: NO AI API NOW

## Absolute rule

**Do not use any external AI/LLM API during current development.**

No OpenAI API, Anthropic API, Gemini API, hosted inference API, or other paid/cloud LLM API may be required for the system to run.

The application must be fully runnable and testable offline/local.

### Required approach

Use provider interfaces/adapters from day one:

```text
LLMProvider
OCRProvider
EmbeddingProvider
ClassifierProvider
ExtractionProvider
```

Implement deterministic/local providers first:

- `MockLLMProvider`
- `MockOCRProvider`
- `MockEmbeddingProvider`
- `MockClassifierProvider`
- `MockExtractionProvider`

If useful and locally available, support optional local engines such as:
- Tesseract
- PaddleOCR
- Ollama
- local embedding models
- local ML models

But **local AI is optional; external AI is disabled by default**.

Configuration must make external calls impossible unless explicitly enabled later:

```text
AI_MODE=mock
LLM_MODE=local|mock|external
EXTERNAL_AI_ENABLED=false
```

Default configuration must always be safe/offline.

Tests must not depend on network access or API keys.

---

# 3. Product Principles

## 3.1 Evidence first

Every important finding must have traceable evidence.

Evidence should ideally contain:
- document ID,
- page number,
- bounding box/region where available,
- extracted text,
- field/table reference where available,
- extraction confidence,
- source document hash/version,
- rule/requirement reference.

Never generate a compliance conclusion without an evidence path.

## 3.2 Verified-law only

The compliance knowledge base is authoritative only when populated and approved by authorized administrators.

The system must never invent a labour-law clause or fabricate a citation.

If no verified source exists:

```text
No verified source found
```

Do not substitute an unverified legal claim.

## 3.3 Human-in-the-loop

The inspector remains responsible for the final decision.

The UI must clearly distinguish:

- detected fact,
- system inference,
- risk assessment,
- suggested verification/action,
- human decision.

## 3.4 Explainability

A risk score must be decomposable into understandable factors.

Example:

```text
Risk Score: 86/100 — High

Factors:
- Missing required record: +25
- Cross-document mismatch: +30
- Repeated unresolved issue: +20
- Pattern anomaly: +11

Evidence:
- Attendance Register, page 7
- Wage Register, page 12
```

Do not expose arbitrary model confidence as if it were legal certainty.

## 3.5 Privacy by design

Use:
- minimum necessary data,
- sensitive-data masking,
- role-based access control,
- encryption in transit and at rest where applicable,
- audit logs,
- secure file handling,
- retention controls,
- access tracing.

Do not use real PII in development/test datasets.

---

# 4. Initial Architecture

Use a **modular monolith** initially, not microservices.

Primary stack:

- Python 3.13 for current development
- Python >=3.11 target
- FastAPI
- PostgreSQL
- SQLAlchemy
- Alembic
- Pydantic / pydantic-settings
- structlog
- pytest
- httpx
- Ruff
- mypy

Storage:
- local filesystem initially
- adapter interface for MinIO/S3 later

Queue:
- in-process/local fallback initially
- Redis + Celery/RQ adapter later

Vector retrieval:
- PostgreSQL + pgvector when enabled
- deterministic/local retrieval fallback for development

Frontend:
- Next.js + TypeScript + Tailwind
- dashboard work may be phased later, but backend contracts must be designed for it from the beginning.

Observability:
- structured logs
- request IDs
- metrics hooks
- OpenTelemetry-compatible architecture
- Prometheus/Grafana/Loki integration later

---

# 5. Local Development Must Not Require Docker

Docker Compose files should exist for reproducible deployment/development, but day-to-day development must work without Docker.

Expected local setup:

```text
Python virtual environment
        +
local PostgreSQL
        +
local filesystem storage
        +
in-process/mock queue
        +
mock/local AI providers
```

Do not block development because Redis, MinIO, Docker or an external LLM is unavailable.

---

# 6. High-Level System Flow

```text
                Inspector / Admin
                       |
                       v
              Web Dashboard / API
                       |
                       v
                FastAPI Backend
                       |
       +---------------+----------------+
       |               |                |
       v               v                v
 Document          Compliance        Security /
 Intelligence      Intelligence      Audit
       |               |
       |               v
       |         Verified KB
       |               |
       +-------+-------+
               |
               v
        Evidence Extraction
               |
               v
        Rule / Requirement Mapping
               |
               v
        Anomaly / Gap Detection
               |
               v
         Risk Scoring Engine
               |
               v
      Explainable Findings/Report
               |
               v
          Human Inspector
```

---

# 7. Document Intelligence

Documents may include, depending on approved scope:
- wage registers,
- attendance registers,
- EPF-related records,
- licences,
- other labour-compliance documents.

Do not hard-code a fixed document list into the architecture.

Pipeline:

```text
Upload
→ validation
→ virus/security checks
→ file hashing
→ metadata registration
→ page rendering
→ OCR
→ document classification
→ structure detection
→ field/table extraction
→ normalization
→ confidence scoring
→ evidence storage
```

Support:
- PDF,
- scanned PDF,
- image documents,
- multi-page documents.

Maintain original files immutably.

Every processing result must be versionable.

---

# 8. Evidence Model

Treat evidence as a first-class domain object.

Minimum concepts:

```text
Document
DocumentPage
Evidence
ExtractedEntity
ExtractedField
ExtractedTable
EvidenceLocation
ProcessingRun
```

Evidence should preserve provenance.

Never overwrite evidence silently.

Use versioned processing runs so future OCR/extraction improvements can be compared.

---

# 9. Compliance Knowledge Base

The knowledge base must support:

```text
Labour Code
  -> Chapter/Section/Clause
      -> Requirement
          -> Applicability
          -> Evidence expectations
          -> Compliance rules
          -> Citation metadata
```

Each source should have:
- unique identifier,
- title,
- source type,
- approved version,
- effective date where applicable,
- content,
- citation metadata,
- approval status,
- version,
- audit information.

Only approved content can be used for official findings.

The retrieval layer should return source references alongside retrieved content.

---

# 10. Compliance Rule Engine

Do not make every rule an LLM prompt.

Prefer deterministic, testable rules where possible.

Rules may evaluate:
- required field presence,
- numeric relationships,
- date relationships,
- cross-document consistency,
- repeated patterns,
- missing records,
- threshold conditions,
- document applicability.

Use an explicit rule representation where practical:

```text
Rule
- rule_id
- requirement_id
- description
- applicability
- inputs
- conditions
- severity
- evidence_requirements
- version
```

LLM/local-model reasoning, when eventually introduced, should supplement—not replace—deterministic validation.

---

# 11. Cross-Document Intelligence

A key differentiator is **cross-document consistency checking**.

Do not treat every PDF independently.

Create a normalized establishment-level data view.

Example:

```text
Attendance Register
        +
Wage Register
        +
EPF-related records
        +
Other records
        |
        v
Normalized compliance facts
        |
        v
Cross-document checks
```

Potential findings:
- employee count mismatch,
- wage/attendance inconsistency,
- missing expected record,
- date mismatch,
- duplicate or contradictory information,
- repeated unresolved issues.

All such findings must point back to source evidence.

---

# 12. Anomaly Detection

Build anomaly detection as a separate module.

Initial deterministic anomaly categories:

1. Missing-field anomaly
2. Missing-document anomaly
3. Cross-document mismatch
4. Duplicate record
5. Date inconsistency
6. Numeric inconsistency
7. Repeated unresolved issue
8. Pattern anomaly

Later, local ML can be introduced behind an adapter.

Never let anomaly detection directly become a legal conclusion.

Correct terminology:

```text
Potential compliance gap
Potential anomaly
Possible inconsistency
Requires verification
```

Avoid:

```text
Guilty
Fraud confirmed
Illegal company
Violation proven
```

unless a human/legal workflow explicitly supplies such a determination outside the AI system.

---

# 13. Risk Scoring

Risk scoring is for **inspection prioritization**.

It should combine explainable factors such as:

```text
Evidence severity
+ anomaly severity
+ recurrence
+ cross-document inconsistency
+ missing information
+ confidence
+ historical unresolved findings
```

The exact weighting must be configurable and versioned.

Example output:

```text
Risk Score: 86/100
Priority: HIGH

Why:
- Cross-document inconsistency: 30
- Missing required information: 25
- Repeated unresolved issue: 20
- Pattern anomaly: 11

Recommended next step:
Verify the cited records with the establishment.
```

Never present the score as probability of guilt.

Store:
- score,
- score version,
- factor list,
- factor values,
- evidence,
- timestamp,
- processing/model version.

---

# 14. Findings

A finding should contain at least:

```text
finding_id
case/establishment_id
finding_type
title
description
status
severity
risk_contribution
confidence
requirement_id
evidence_ids
recommended_verification
rule_version
created_at
updated_at
```

Statuses may include:

```text
new
under_review
verified
dismissed
resolved
```

Do not allow an AI-generated finding to silently become a final legal decision.

---

# 15. Inspector Experience

The dashboard should optimize for fast investigation.

A finding page should show:

```text
Finding
↓
Risk / Priority
↓
Why this was flagged
↓
Evidence
↓
Document/page location
↓
Applicable verified requirement
↓
Related documents
↓
Suggested verification
↓
Inspector decision / notes
↓
Audit history
```

Provide document-side evidence highlighting where possible.

The inspector should be able to:
- accept/review a finding,
- dismiss it with reason,
- add notes,
- request verification,
- see supporting evidence,
- see the rule/source,
- inspect audit history.

---

# 16. Inspector Copilot

The Copilot is an assistant layer, not the authority.

It may eventually answer questions such as:

```text
Why was this establishment flagged?
Show evidence for this finding.
Which records are inconsistent?
What should the inspector verify next?
Which verified requirement is related?
Summarize this case.
```

Every compliance-related answer must be grounded in available evidence and approved KB content.

If grounding is insufficient:

```text
Insufficient verified evidence.
```

Do not hallucinate.

Because external AI is currently prohibited, implement the Copilot interface and service contract now using deterministic/mock responses.

---

# 17. Security and Governance

Implement security as architecture, not as a later patch.

Required concepts:

```text
User
Role
Permission
Session/Auth abstraction
AuditLog
AccessLog
DataClassification
RetentionPolicy
```

RBAC should support future roles such as:

```text
Inspector
Supervisor
Auditor
Admin
Knowledge Base Admin
```

All sensitive operations should create audit events.

Audit events should record:
- actor,
- action,
- resource,
- timestamp,
- request ID,
- result/status,
- relevant metadata.

Never log secrets or raw sensitive information unnecessarily.

---

# 18. Data Protection

Development datasets must be synthetic.

Create synthetic:
- establishments,
- employees,
- documents,
- records,
- findings,
- anomalies,
- risk scores.

Do not place real Aadhaar, PAN, bank details, phone numbers, addresses or other sensitive personal data into repository fixtures.

Sensitive fields should support masking/redaction.

Design for applicable Indian government data-protection and security requirements, including DPDP-related controls and applicable UIDAI/MeitY guidance, without hard-coding unsupported legal claims.

Legal policy text itself must come from the approved knowledge base.

---

# 19. No Hallucinated Legal Content

This is a hard requirement.

Never:
- invent a section number,
- invent a labour-code clause,
- invent a citation,
- fabricate a government notification,
- cite a source that was not actually retrieved from the approved KB.

If the source is unavailable:

```text
No verified source found.
```

The system should distinguish:

```text
Observed fact
Derived fact
Rule result
Risk assessment
Suggested action
Human decision
```

---

# 20. API Design

Use versioned APIs:

```text
/api/v1/health
/api/v1/health/ready
/api/v1/documents
/api/v1/establishments
/api/v1/findings
/api/v1/evidence
/api/v1/risk
/api/v1/knowledge-base
/api/v1/feedback
/api/v1/audit
/api/v1/admin
```

Phase 1 must at minimum provide:

```text
GET /api/v1/health
GET /api/v1/health/ready
GET /api/v1/metrics
```

OpenAPI documentation must work at:

```text
/docs
```

---

# 21. Database

Use PostgreSQL.

Use SQLAlchemy models and Alembic migrations.

Expected domain models include:

```text
Establishment
Document
DocumentPage
ExtractedEntity
ExtractedField
ExtractedTable
ComplianceRequirement
LabourCodeClause
Finding
Evidence
RiskScore
RiskFactor
InspectorFeedback
AuditLog
User
Role
Case
CaseNote
KnowledgeBaseVersion
ProcessingRun
```

Do not create all domain complexity in Phase 1.

Phase 1 establishes infrastructure.
Phase 2 introduces core domain models and migrations.

---

# 22. Storage

Create an object-storage abstraction:

```text
ObjectStorage
├── LocalFilesystemStorage
└── MinioS3Storage
```

The rest of the application must not directly depend on filesystem paths.

Store:
- original document,
- derived page images,
- OCR artifacts,
- extracted artifacts,
- reports.

Use immutable/versioned artifact references.

---

# 23. Background Processing

Long-running document processing must not block HTTP requests.

Use a task abstraction:

```text
DocumentProcessingTask
OCRTask
ClassificationTask
ExtractionTask
ComplianceMappingTask
AnomalyDetectionTask
RiskScoringTask
ReportGenerationTask
```

Local mode may execute tasks synchronously/in-process for simplicity.

Production mode can use Redis + Celery/RQ.

Keep the task interface identical between modes.

---

# 24. Testing Requirements

Testing is mandatory.

Minimum:

### Unit tests
- schemas
- normalization
- deterministic rules
- anomaly detectors
- risk scoring
- evidence mapping
- masking
- permissions

### Integration tests
- API
- PostgreSQL
- repositories
- object storage adapter
- knowledge-base retrieval

### End-to-end tests
Synthetic golden dataset:

```text
Upload document
→ process
→ extract
→ map
→ detect anomaly
→ create finding
→ calculate risk
→ return explainable result
```

No test may require an external AI API.

---

# 25. Golden Dataset

Create synthetic datasets with expected outputs.

Include examples such as:

```text
clean establishment
missing record
cross-document mismatch
repeated issue
high-risk synthetic case
low-confidence extraction
no verified KB source
```

Golden cases should test both positive and negative findings.

The goal is reproducible evaluation.

---

# 26. Observability

Use structured JSON logging.

Every request should have:
- request ID,
- timestamp,
- endpoint,
- actor where available,
- duration,
- result/status.

Future observability integration:

```text
OpenTelemetry
Prometheus
Grafana
Loki
```

Do not log sensitive document contents by default.

---

# 27. Configuration

Use environment-based typed settings.

Never commit secrets.

Provide:

```text
.env.example
```

Example categories:

```text
APP_ENV
DATABASE_URL
STORAGE_MODE
STORAGE_PATH
REDIS_URL
AI_MODE
LLM_MODE
EXTERNAL_AI_ENABLED
OCR_MODE
KB_MODE
LOG_LEVEL
```

Safe defaults:

```text
AI_MODE=mock
LLM_MODE=mock
EXTERNAL_AI_ENABLED=false
STORAGE_MODE=local
```

---

# 28. Repository Structure

Target structure:

```text
Shram-Drishti AI/
├── backend/
│   ├── app/
│   │   ├── api/v1/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   │   ├── document_intelligence/
│   │   │   ├── ocr/
│   │   │   ├── extraction/
│   │   │   ├── knowledge_base/
│   │   │   ├── anomaly/
│   │   │   ├── risk/
│   │   │   ├── feedback/
│   │   │   ├── audit/
│   │   │   └── storage/
│   │   ├── repositories/
│   │   └── tasks/
│   ├── alembic/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── e2e/
├── data/
│   └── golden/
├── docs/
│   ├── adrs/
│   └── runbooks/
├── evaluation/
├── frontend/
├── infra/
│   ├── docker/
│   ├── compose/
│   ├── observability/
│   └── k8s/
├── scripts/
│   ├── dev/
│   ├── db/
│   └── ops/
├── .github/workflows/
├── .env.example
├── Makefile
├── README.md
├── SECURITY.md
└── AGENTS.md
```

---

# 29. Phase Roadmap

## Phase 1 — Foundation

Build:
- FastAPI app
- configuration
- logging
- PostgreSQL connection
- Alembic
- health endpoints
- test setup
- synthetic seed entrypoint
- local storage abstraction
- provider interfaces
- mock AI/OCR providers
- Docker/Compose scaffolding
- CI
- security guardrails
- documentation

Acceptance:
- app starts locally,
- database connects,
- `/health` works,
- `/health/ready` checks DB,
- OpenAPI works,
- pytest passes,
- lint/typecheck pass,
- no external AI call is required.

## Phase 2 — Domain Model

Build:
- domain SQLAlchemy models,
- migrations,
- repositories,
- synthetic data,
- golden dataset,
- core API schemas.

## Phase 3–4 — Document Intelligence

Build:
- upload,
- file validation,
- document metadata,
- page processing,
- OCR adapter,
- classification,
- confidence,
- evidence locations.

## Phase 5 — Extraction

Build:
- entities,
- fields,
- tables,
- normalization,
- cross-document normalized facts.

## Phase 6 — Compliance Intelligence

Build:
- approved KB,
- requirements,
- clause versions,
- retrieval,
- citation/evidence grounding,
- applicability mapping.

## Phase 7 — Anomaly Detection

Build:
- missing data detection,
- mismatches,
- duplicates,
- date/numeric inconsistencies,
- repeated issues,
- pattern detection.

## Phase 8 — Risk & Explainability

Build:
- configurable risk factors,
- risk score,
- score explanation,
- evidence-weighted findings,
- inspection priority.

## Phase 9 — Inspector Dashboard

Build:
- Next.js dashboard,
- establishment list,
- case view,
- document viewer,
- evidence highlighting,
- risk score,
- findings,
- inspector actions.

## Phase 10 — Feedback / Audit / Governance

Build:
- inspector feedback,
- audit,
- user/role management,
- configuration,
- evaluation linkage.

## Phase 11 — Evaluation / E2E

Build:
- golden-data pipeline,
- metrics,
- end-to-end tests,
- error analysis,
- robustness evaluation.

## Phase 12 — Production Hardening

Build:
- deployment,
- security hardening,
- performance,
- backup/restore,
- monitoring,
- retention,
- operational runbooks,
- disaster recovery.

---

# 30. Production Readiness Definition

Do not call the system production-ready merely because it runs.

Production readiness requires:

### Reliability
- health/readiness checks,
- graceful failures,
- retry policies,
- idempotent processing,
- durable job state.

### Security
- authentication,
- authorization/RBAC,
- secrets management,
- encryption,
- secure uploads,
- audit logging,
- sensitive-data controls.

### Data integrity
- transactions,
- migrations,
- immutable originals,
- versioned processing,
- evidence provenance.

### Explainability
- every finding traceable to evidence,
- every compliance citation traceable to approved KB,
- every risk score traceable to factors.

### AI safety
- external AI disabled by default,
- provider abstraction,
- no hallucinated legal claims,
- confidence thresholds,
- human verification,
- deterministic fallback behavior.

### Observability
- logs,
- metrics,
- traces,
- error monitoring,
- processing statistics.

### Operations
- backup/restore,
- deployment documentation,
- rollback strategy,
- runbooks,
- health monitoring.

### Testing
- unit,
- integration,
- E2E,
- security,
- performance,
- golden-data evaluation.

---

# 31. Killer Differentiation

Do not build a generic:

> PDF + OCR + RAG + AI score

system.

The product should emphasize differentiated capabilities:

## A. Evidence Graph

Connect:

```text
Document
→ Page
→ Extracted Fact
→ Evidence
→ Compliance Requirement
→ Finding
→ Risk Factor
```

This makes every result auditable.

## B. Cross-Document Compliance Graph

Correlate multiple records from the same establishment instead of analysing PDFs independently.

## C. Explainable Risk Prioritization

Show exactly why an establishment/finding received its priority score.

## D. Verification-First Inspector Workflow

Instead of saying “violation detected”, the system says:

```text
Potential gap detected
Evidence:
...
Verified requirement:
...
Suggested verification:
...
Inspector decision:
...
```

These principles should be reflected in the product architecture and UX.

---

# 32. Development Rules for Agents

When an AI coding agent works on this repository:

1. Read this `AGENTS.md` before changing code.
2. Do not introduce an external AI dependency unless explicitly requested.
3. Do not require API keys for tests.
4. Prefer deterministic implementations first.
5. Keep provider interfaces stable.
6. Keep legal/compliance logic testable and explicit.
7. Do not fabricate legal content.
8. Do not bypass evidence provenance.
9. Do not remove human review controls.
10. Do not silently change risk-score semantics.
11. Add tests for every meaningful domain behavior.
12. Update documentation when architecture changes.
13. Use migrations for database changes.
14. Never commit secrets.
15. Never add real PII to fixtures.
16. Keep local-no-Docker development working.
17. Avoid premature microservices.
18. Avoid unnecessary dependencies.
19. Preserve backward-compatible API contracts where possible.
20. Explain architectural tradeoffs in ADRs when making significant changes.

---

# 33. Definition of Done for Any Feature

A feature is complete only when:

```text
[ ] Domain behavior implemented
[ ] API/schema implemented where required
[ ] Persistence implemented where required
[ ] Validation implemented
[ ] Error handling implemented
[ ] Security/authorization considered
[ ] Evidence/provenance considered
[ ] Unit tests added
[ ] Integration tests added where relevant
[ ] No external AI dependency introduced
[ ] Documentation updated
[ ] Logging/observability added where useful
[ ] Local development works
[ ] Existing tests still pass
```

---

# 34. First Implementation Order

Start in this exact order unless a documented architectural reason requires otherwise:

1. Repository structure
2. Python environment/config
3. FastAPI application
4. PostgreSQL session layer
5. Alembic
6. Structured logging/request ID
7. Health/readiness endpoints
8. Base API error handling
9. Local object-storage adapter
10. Provider interfaces
11. Deterministic mock providers
12. Test infrastructure
13. Synthetic seed infrastructure
14. Security foundations
15. CI
16. Documentation
17. Domain models
18. Document processing pipeline
19. Knowledge base
20. anomaly detection
21. risk scoring
22. dashboard
23. production hardening

---

# 35. Final Product Contract

The finished system should be able to communicate a case like this:

```text
ESTABLISHMENT
Example Establishment

INSPECTION PRIORITY
86 / 100 — HIGH

WHY FLAGGED
1. Cross-document inconsistency
2. Missing required record
3. Repeated unresolved issue
4. Pattern anomaly

EVIDENCE
- Attendance Register — Page 7
- Wage Register — Page 12

VERIFIED REQUIREMENT
[Approved KB source/version]

SYSTEM INTERPRETATION
Potential compliance gap requiring verification.

SUGGESTED ACTION
Verify the cited records and supporting documents.

HUMAN DECISION
[Inspector review required]

AUDIT
[Complete history available]
```

The central product promise is:

> **Shram-Drishti AI does not replace the labour inspector. It makes the inspector faster, better informed, evidence-grounded, and able to prioritize high-risk cases with an auditable chain from document → evidence → requirement → finding → risk → human decision.**
