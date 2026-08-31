# ADR-0004: Synthetic corpus with injected ground-truth defects as the evaluation backbone

- **Status:** Accepted
- **Date:** 2026-08-31

## Context

To prove detectors work we need labeled anomalies — but no real compliance data may be
used (privacy), and there is no public labelled dataset for Indian labour registers.
Additionally the OCR layer must be exercised on something image-like, not plain text.

## Decision

1. A generator renders realistic register pages as PNGs (wage, attendance, EPF,
   licence) with PIL — headers, ruled rows, per-cell bounding boxes — and writes a
   **ground-truth sidecar** (`*.png.gt.json`) beside each image describing every cell.
2. Defects are **injected deliberately** (an employee missing from the wage register,
   days_present < days_paid, low EPF base, blank deductions, a duplicated row, an
   expired licence, noisy OCR) and each injection is recorded as a **label**.
   Because every defect is injected, recall/precision against ground truth is exact.
3. Tiered corpus: 12 named golden tiers (clean, missing-record, cross-doc-mismatch,
   repeated-issue, high-risk, low-confidence, ...) plus 68 randomized establishments
   seeded from weighted tiers — 80 total, ~600 documents.
4. `MockOCRProvider` reads the sidecars (deterministic degradation per tier), so the
   whole pipeline — image → OCR → extraction → facts → detectors — is exercised
   end-to-end with zero network and zero real PII.
5. The evaluation harness consumes the same labels to produce per-type P/R/F1,
   ROC-AUC, precision@k and charts in one command.

## Consequences

- Metrics are reproducible bit-for-bit from a seed; CI could run them.
- The noisy-OCR tier lets us measure OCR-quality effects explicitly (header recovery,
  confidence bands, arithmetic gating) instead of assuming them.
- Corpus generation is a dev-time dependency; production inputs plug into the same
  pipeline without the generator.
- The 0.977 micro-F1 is a property of this corpus — the report says so, and frames
  per-type recall (every injected defect found) as the headline number.
