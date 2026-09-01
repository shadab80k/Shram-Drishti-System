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
| Silent tampering with findings/decisions history | Hash-chained `AuditLog` (`prev_hash` + SHA-256 over content fields, monotonic `seq`); `GET /api/v1/audit/verify` walks the chain; every event carries the live request ID |
| Evidence substitution | Originals stored immutably keyed by content SHA-256; re-processing creates new versioned runs, never overwrites; `scripts/ops/verify_integrity.py` cross-checks DB↔storage (missing objects, SHA-256 mismatches, orphans) |
| Unauthorized access to findings/documents | RBAC (inspector/supervisor/auditor/kb_admin/admin), per-endpoint `require_permission`, 403s verified by integration tests |
| Credential/secrets leakage | No secrets in repo; `.env.example` documents keys; demo tokens are env-rotatable (`DEMO_TOKENS`) and production **refuses to boot** on the committed defaults |
| PII exposure in logs | Structured logs carry request IDs and endpoint metadata only — document contents are never logged |
| Sensitive fields in extracted text | PII-shaped values masked **at the API boundary** (evidence endpoints, finding detail) while stored evidence rows stay byte-identical for provenance — separation proven by tests (`core/masking.py`, ADR-0007) |
| Malicious uploads | Magic-byte MIME sniffing (declared Content-Type never trusted), PNG/JPEG/PDF allowlist, 25 MB cap, storage keys canonically confined to the storage root (traversal-safe, tested) |
| Brute-force/abuse of demo API | In-process fixed-window rate limiting per token with bounded bookkeeping (expired buckets swept) |
| Clickjacking / MIME sniffing / embedding | Security headers on every response (incl. error envelopes): nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `CSP default-src 'none'`, HSTS in production |
| Accidental external AI/data egress | Provider registry refuses external/api/cloud modes unless explicitly enabled; startup guard validates AI safety settings; tests run offline |
| Unsafe production configuration | `APP_ENV=production` startup guard refuses wildcard/loopback/dev-default CORS origins and committed demo tokens |

## Data handling rules

1. **Synthetic-only in this repo.** Never commit real registers, real names, real IDs
   (Aadhaar/PAN/UAN/phone/bank), even "anonymized" samples. The corpus generator exists
   precisely so this is never necessary.
2. Originals are immutable: uploads are content-addressed and write-once.
3. Retention: synthetic corpus and demo DB are regenerable at any time via
   `python scripts/dev/bootstrap.py --reset`. A production retention schedule is part
   of the DPDP pack in the adoption roadmap.
4. Masking is applied at the API presentation boundary (`GET /evidence/…`, evidence
   lists, finding detail); stored evidence text stays byte-exact so provenance remains
   verifiable against the immutable original (ADR-0007).

## Reporting a vulnerability

Please open a GitHub issue marked **security** or contact the maintainer directly —
do not open a public PR with exploit details. For a government deployment, VAPT is
performed by a CERT-In empanelled agency before go-live (roadmap Phase 2).

## Hardening checklist for any real deployment

- [ ] Replace demo tokens with Parichay SSO/OIDC (tokens are already env-rotatable
      via `DEMO_TOKENS`; production refuses the committed defaults at startup)
- [ ] Serve behind TLS at the gateway (HSTS and the security-header set are already
      emitted by the app in production mode)
- [ ] PostgreSQL with least-privilege app role; encrypted at rest
- [ ] Object storage (MinIO/S3) with bucket policies, not local FS
- [ ] Secrets manager, not `.env` files
- [ ] CERT-In VAPT + STQC audit pass
- [ ] DPDP data map, retention schedule, breach runbook
- [ ] Audit-log off-box replication
- [ ] Rate limits per real user/session, not demo token
