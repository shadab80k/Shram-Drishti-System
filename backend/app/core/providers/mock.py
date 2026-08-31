"""Deterministic mock providers (the default AI mode).

- MockOCR: simulates OCR by reading a golden sidecar (``<key>.gt.json``)
  written by the synthetic corpus generator, then applies configurable
  degradation (typos, dropped lines, low confidence) so downstream
  extraction robustness is measurable. For arbitrary uploaded images with
  no sidecar it returns an honest empty result with low confidence.
- MockClassifier: keyword/structure scoring over OCR text.
- MockLLM: deterministic grounded responses (never invents law).
- MockEmbedding: stable hash-based bag-of-words vectors.
"""

import hashlib
import json
from pathlib import Path

from app.core.config import get_settings
from app.core.providers.interfaces import (
    ClassificationResult,
    ClassifierProvider,
    EmbeddingProvider,
    LLMProvider,
    LLMResponse,
    OCRLine,
    OCRPageResult,
    OCRProvider,
)

# ---------------------------------------------------------------- OCR ----


def _typo(text: str, rng: "DeterministicRandom") -> str:
    """Corrupt one character (digits excluded from removal) to simulate OCR noise."""
    if len(text) < 3:
        return text
    idx = rng.randint(0, len(text) - 1)
    ch = text[idx]
    if ch.isdigit():
        # digit drift: +/-1 on the digit
        drifted = str(max(0, (int(ch) + rng.randint(0, 1) * 2 - 1)) % 10)
        return text[:idx] + drifted + text[idx + 1 :]
    return text[:idx] + "x" + text[idx + 1 :]


class DeterministicRandom:
    """Small deterministic PRNG (mulberry32) - no external deps, reproducible."""

    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFF

    def randint(self, lo: int, hi: int) -> int:
        self.state = (self.state * 1664525 + 1013904223) & 0xFFFFFFFF
        return lo + (self.state % (hi - lo + 1))

    def chance(self, pct: int) -> bool:
        return self.randint(0, 99) < pct


class MockOCRProvider(OCRProvider):
    """Simulated OCR over golden sidecars with degradation profiles."""

    name = "mock-ocr"

    def __init__(self, storage_root: str | None = None) -> None:
        self.root = Path(storage_root or get_settings().storage_path)

    def run(self, image_bytes: bytes, page_number: int = 1) -> OCRPageResult:  # noqa: ARG002
        return OCRPageResult(page_number=page_number, lines=[], provider=self.name)

    def run_from_key(self, storage_key: str, page_number: int, noise_pct: int = 0) -> OCRPageResult:
        """Read the golden sidecar for a page and degrade it deterministically."""
        sidecar = self.root / (storage_key + ".gt.json")
        if not sidecar.exists():
            # Honest simulation: unknown image -> no text recognized.
            return OCRPageResult(page_number=page_number, lines=[], provider=self.name)

        gt = json.loads(sidecar.read_text(encoding="utf-8"))
        rng = DeterministicRandom(_stable_seed(storage_key))
        lines: list[OCRLine] = []
        for entry in gt["lines"]:
            text = entry["text"]
            confidence = float(entry.get("confidence", 0.97))
            if rng.chance(noise_pct):
                text = _typo(text, rng)
                confidence *= 0.72
            if rng.chance(noise_pct // 3):
                continue  # dropped line
            lines.append(
                OCRLine(
                    text=text,
                    bbox=tuple(entry["bbox"]),
                    confidence=round(max(0.25, confidence), 3),
                )
            )
        return OCRPageResult(page_number=page_number, lines=lines, provider=self.name)


class MockClassifierProvider(ClassifierProvider):
    """Deterministic keyword scoring classifier."""

    name = "mock-classifier"

    KEYWORDS: dict[str, list[str]] = {
        "wage_register": ["WAGE REGISTER", "GROSS", "DEDUCTIONS", "NET PAY"],
        "attendance_register": ["ATTENDANCE REGISTER", "DAYS PRESENT"],
        "epf_statement": ["EPF", "PROVIDENT FUND", "CONTRIBUTION"],
        "licence": ["LICENCE", "LICENSE", "REGISTRATION CERTIFICATE"],
    }

    def classify(self, text: str) -> ClassificationResult:
        upper = text.upper()
        scores: dict[str, float] = {}
        for doc_type, keywords in self.KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in upper)
            scores[doc_type] = round(hits / len(keywords), 3)
        best_type = max(scores, key=lambda k: scores[k], default="unknown")
        best = scores.get(best_type, 0.0)
        if best == 0:
            return ClassificationResult("unknown", 0.2, scores)
        # normalize against runner-up for a [0.5..1] confidence
        ranked = sorted(scores.values(), reverse=True)
        runner = ranked[1] if len(ranked) > 1 else 0.0
        confidence = round(min(0.99, 0.5 + (best - runner) / 2), 3)
        return ClassificationResult(best_type, confidence, scores)


class MockLLMProvider(LLMProvider):
    """Deterministic 'grounded only' LLM mock - never invents legal content."""

    name = "mock-llm"

    def complete(self, prompt: str, context: list[str] | None = None) -> LLMResponse:
        if not context:
            return LLMResponse(
                text="Insufficient verified evidence.",
                grounded=False,
            )
        return LLMResponse(
            text=(
                "Grounded response derived from approved knowledge-base content only: "
                + " ".join(context[:2])
            ),
            grounded=True,
            sources=[f"ctx-{i}" for i in range(len(context[:2]))],
        )


class MockEmbeddingProvider(EmbeddingProvider):
    """Stable hash-based bag-of-words embeddings (dim=64)."""

    name = "mock-embedding"
    dim = 64

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            vec = [0.0] * self.dim
            for token in t.lower().split():
                h = int(hashlib.md5(token.encode()).hexdigest(), 16)
                vec[h % self.dim] += 1.0
            norm = sum(v * v for v in vec) ** 0.5 or 1.0
            out.append([round(v / norm, 6) for v in vec])
        return out


def _stable_seed(key: str) -> int:
    return int(hashlib.md5(key.encode()).hexdigest()[:8], 16)


__all__ = [
    "MockClassifierProvider",
    "MockEmbeddingProvider",
    "MockLLMProvider",
    "MockOCRProvider",
    "DeterministicRandom",
    "_typo",
]
