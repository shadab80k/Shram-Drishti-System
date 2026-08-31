# Security Policy — Shram-Drishti AI

## Status of this repository

This is a **reference implementation with synthetic data only**. No real employer
documents, no real PII, no real legal text. Security controls below are implemented
in code; production deployment adds the clearances listed in
`docs/GOVT_ADOPTION_ROADMAP.md` (Phase 2).

## Threat model (what the controls target)

| Threat | Control |
|---|---|
| Hallucinated legal citations influencing decisions | Only `approved` KB requirements can back findings; copilot answers assembled from stored records; ungrounded → "Insufficient verified evidence." |
| Silent tampering with findings/decisions history | Hash-chained `AuditLog` (`prev_hash` + SHA-256 over content fields, monotonic `seq`); `GET /api/v1/audit/verify` walks the chain |
| Evidence substitution | Originals stored immutably keyed by content SHA-256; re-processing creates new versioned runs, never overwrites |
| Unauthorized access to findings/documents | RBAC (inspector/supervisor/auditor/kb_admin/admin), per-endpoint `require_permission`, 403s verified by integration tests |
| Credential/secrets leakage | No secrets in repo; `.env.example` documents keys; demo tokens are named `*-token-1` and clearly demo-only |
| PII exposure in logs | Structured logs carry request IDs and endpoint metadata only — document contents are never logged |
| Sensitive fields in extracted text | Regex masking for Aadhaar/PAN/UAN/phone/bank patterns (`core/masking.py`); development data is synthetic by policy |
| Brute-force/abuse of demo API | In-process fixed-window rate limiting per token (configurable per minute) |
| Accidental external AI/data egress | Provider registry refuses external/api/cloud modes unless explicitly enabled; startup guard validates AI safety settings; tests run offline |

## Data handling rules

1. **Synthetic-only in this repo.** Never commit real registers, real names, real IDs
   (Aadhaar/PAN/UAN/phone/bank), even "anonymized" samples. The corpus generator exists
   precisely so this is never necessary.
2. Originals are immutable: uploads are content-addressed and write-once.
3. Retention: synthetic corpus and demo DB are regenerable at any time via
   `python scripts/dev/bootstrap.py --reset`. A production retention schedule is part
   of the DPDP pack in the adoption roadmap.
4. Masking is applied at the service layer before any derived text leaves the pipeline.

## Reporting a vulnerability

Please open a GitHub issue marked **security** or contact the maintainer directly —
do not open a public PR with exploit details. For a government deployment, VAPT is
performed by a CERT-In empanelled agency before go-live (roadmap Phase 2).

## Hardening checklist for any real deployment

- [ ] Replace demo tokens with Parichay SSO/OIDC
- [ ] Serve behind TLS, HSTS, security headers at the gateway
- [ ] PostgreSQL with least-privilege app role; encrypted at rest
- [ ] Object storage (MinIO/S3) with bucket policies, not local FS
- [ ] Secrets manager, not `.env` files
- [ ] CERT-In VAPT + STQC audit pass
- [ ] DPDP data map, retention schedule, breach runbook
- [ ] Audit-log off-box replication
- [ ] Rate limits per real user/session, not demo token
