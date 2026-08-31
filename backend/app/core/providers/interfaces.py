"""Provider interfaces for AI capabilities.

Hard rule (AGENTS.md): no external AI API during development. Every capability
is behind an interface; deterministic mock implementations are the default.
`registry.get_*()` is the only construction path and it refuses to build an
external provider when EXTERNAL_AI_ENABLED=false.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class OCRLine:
    """A single OCR-recognized line with geometry (pixel coords, page space)."""

    text: str
    bbox: tuple[int, int, int, int]  # x0, y0, x1, y1
    confidence: float


@dataclass
class OCRPageResult:
    page_number: int
    lines: list[OCRLine] = field(default_factory=list)
    provider: str = "mock"

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


@dataclass
class OCRResult:
    pages: list[OCRPageResult] = field(default_factory=list)
    provider: str = "mock"

    @property
    def text(self) -> str:
        return "\n\n".join(page.text for page in self.pages)


class OCRProvider(ABC):
    name: str = "ocr"

    @abstractmethod
    def run(self, image_bytes: bytes, page_number: int = 1) -> OCRPageResult:
        """Recognize text on one page image."""


@dataclass
class ClassificationResult:
    doc_type: str
    confidence: float
    scores: dict[str, float] = field(default_factory=dict)


class ClassifierProvider(ABC):
    name: str = "classifier"

    @abstractmethod
    def classify(self, text: str) -> ClassificationResult:
        """Classify a document's text into a doc type."""


@dataclass
class ExtractionResult:
    """Structured extraction for one document.

    fields: flat key-value pairs (e.g. establishment_name, wage_period)
    tables: list of tables, each a dict of column_name -> list of cell dicts
            {"value", "bbox", "confidence"}
    """

    fields: dict[str, ExtractedValue] = field(default_factory=dict)
    tables: list[ExtractedTable] = field(default_factory=list)
    provider: str = "mock"


@dataclass
class ExtractedValue:
    value: str
    bbox: tuple[int, int, int, int] | None = None
    confidence: float = 1.0
    page: int = 1


@dataclass
class ExtractedTable:
    name: str
    page: int
    columns: list[str]
    rows: list[dict[str, Cell]]


@dataclass
class Cell:
    value: str
    bbox: tuple[int, int, int, int] | None = None
    confidence: float = 1.0


class ExtractionProvider(ABC):
    name: str = "extraction"

    @abstractmethod
    def extract(self, ocr_result: OCRResult) -> ExtractionResult:
        """Parse OCR text into structured fields/tables."""


@dataclass
class LLMResponse:
    text: str
    grounded: bool
    sources: list[str] = field(default_factory=list)


class LLMProvider(ABC):
    name: str = "llm"

    @abstractmethod
    def complete(self, prompt: str, context: list[str] | None = None) -> LLMResponse:
        """Answer grounded in context. Mock returns deterministic responses."""


class EmbeddingProvider(ABC):
    name: str = "embedding"

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Deterministic embeddings (hash-based) for retrieval."""


@dataclass
class AnomalyModelResult:
    """Unsupervised pattern-anomaly output for one establishment feature vector."""

    score: float  # 0..1, higher = more anomalous
    anomaly: bool
    top_features: list[str] = field(default_factory=list)


class AnomalyModelProvider(ABC):
    name: str = "anomaly_model"

    @abstractmethod
    def score_establishment(self, features: dict[str, float]) -> AnomalyModelResult:
        """Score one establishment's feature vector for pattern anomalies."""
