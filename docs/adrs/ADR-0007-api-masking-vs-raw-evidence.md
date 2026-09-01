# ADR-0007: Mask PII at the API boundary; stored evidence stays byte-identical

- **Status:** Accepted
- **Date:** 2026-09-01

## Context

Two requirements pull in opposite directions. Privacy-by-design says PII-shaped values
(Aadhaar/PAN/UAN/phone/bank patterns) must not leak into API responses. Evidence-first
provenance says the stored extracted text must remain exactly what the OCR produced —
if masking rewrote the stored row, the evidence would no longer be a faithful record of
the document, and re-verification (or an audit dispute) would compare against altered
data.

## Decision

1. Masking is applied **only at the presentation boundary**: `GET /evidence/{id}`,
   the per-document evidence list, and the finding-detail evidence block run every
   text field through `mask_text()` (regex patterns keep first/last character so a
   masked value stays recognizable to an authorized reviewer without being usable).
2. Masked responses carry `masked: true` plus an explicit note, so consumers never
   mistake the response for the stored original.
3. The DB rows are never rewritten. Tests prove the separation: the same evidence row
   reads back byte-identical from the DB while the API response is masked.
4. Masks are not applied to document page images (the artifact itself) — access to
   images stays permission-gated (`evidence.read`), which is the correct control for
   originals; blurring image regions is a possible future enhancement, not a silent rewrite.

## Consequences

- Provenance is unimpaired: any finding's evidence text can be re-checked against the
  immutable original bytes and the stored SHA-256.
- Reviewers see masked values in lists/details but can verify the underlying record
  through the permission-gated image viewer.
- Masking is a display concern in one layer; a future DB-level encryption or
  field-policy change would not need to touch the API contracts.
