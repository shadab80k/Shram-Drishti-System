# ADR-0002: Deterministic primary risk scorer, ML as benchmark only

- **Status:** Accepted
- **Date:** 2026-08-31

## Context

A risk score that drives (inspection prioritization) in a government context must be
explainable to the establishment and defensible in an audit: "why 86?" must decompose
into named factors with values, each traceable to evidence and findings. An off-the-shelf
classifier gives a probability, not an audit narrative — and its confidence number would
be misread as legal certainty.

At the same time, this project's data-science value depends on knowing whether the
engineered features actually separate risky establishments.

## Decision

1. **Primary scorer = deterministic weighted-factor engine** (`risk-v1`):
   `score = Σ severity_points(type) × type_weight × confidence_band(finding) + pattern contribution`.
   Weights are versioned config. Every point stores the finding IDs it came from.
2. **Benchmark = supervised model** (GradientBoosting over the ~40-feature establishment
   feature store, 5-fold CV, out-of-fold probabilities, SHAP global importance with a
   permutation fallback). Its metrics land in the evaluation report and a persisted model
   card + experiment log; it is **never** used for official scoring.
3. The evaluation harness reports both, plus a logistic-regression baseline, so the
   comparison is honest rather than promotional.

## Consequences

- "Why flagged" is a data structure, not an explanation generated after the fact —
  the dashboard renders factors directly.
- The ML benchmark's perfect CV ROC-AUC is reported **with** the caveat that the label
  is derivable from features on this synthetic corpus — the honest reading is
  "the feature store carries full signal", not "deploy the GBM".
- Weights can be tuned per state/period by editing versioned config, with no retraining story.
