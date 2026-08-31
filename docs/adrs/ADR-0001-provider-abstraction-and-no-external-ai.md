# ADR-0001: Provider-abstraction AI layer with external modes disabled by default

- **Status:** Accepted
- **Date:** 2026-08-31

## Context

The product constraint is absolute: during current development the system must run fully
offline — no OpenAI/Anthropic/Gemini/hosted inference calls, no API keys for tests. At the
same time the architecture must not paint us into a corner: real OCR (PaddleOCR/Tesseract)
and local models (Ollama) are legitimate later options, and the code must be ready for them.

## Decision

1. Define narrow provider interfaces at the system boundary:
   `LLMProvider`, `OCRProvider`, `ClassifierProvider`, `ExtractionProvider`,
   `EmbeddingProvider` (+ `AnomalyModel` adapter for ML).
2. Ship deterministic local implementations for every interface
   (`MockLLMProvider`, `MockOCRProvider`, ...). MockOCR is not a stub: it reads
   golden sidecar files next to the page images and applies deterministic degradation
   (typos, dropped lines, reduced confidence) driven by a seeded RNG, so OCR "quality"
   is a controllable experimental variable.
3. All provider construction goes through a registry with a guard: any mode string
   containing `external` / `api` / `cloud` raises unless `EXTERNAL_AI_ENABLED=true`
   **and** the operator explicitly sets the mode. Default settings (`AI_MODE=mock`,
   `EXTERNAL_AI_ENABLED=false`) make an external call impossible by accident.
4. A startup check (`validate_ai_safety`) fails the app if settings would enable external AI.

## Consequences

- Tests and the whole demo run with zero network access.
- Swapping in a real OCR engine later is implementing one interface + one config value —
  no pipeline or API churn.
- Mock OCR being degradation-capable gave us the noisy-OCR ground-truth tier "for free",
  which is what makes the OCR-quality caveat on pattern-anomaly findings evidence-based.
