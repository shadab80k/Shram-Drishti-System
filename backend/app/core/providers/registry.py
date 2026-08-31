"""Provider registry with the no-external-AI startup guard.

The only way the app obtains providers. If EXTERNAL_AI_ENABLED=false, any
request for an external provider mode raises at startup - an external call
cannot happen by accident or misconfiguration default.
"""

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.providers.interfaces import (
    ClassifierProvider,
    EmbeddingProvider,
    LLMProvider,
    OCRProvider,
)
from app.core.providers.mock import (
    MockClassifierProvider,
    MockEmbeddingProvider,
    MockLLMProvider,
    MockOCRProvider,
)

logger = get_logger("app.providers")


class ExternalAIEnabledError(RuntimeError):
    pass


def _guard(mode: str) -> None:
    settings = get_settings()
    if mode in ("external", "api", "cloud") and not settings.external_ai_enabled:
        msg = (
            f"Provider mode '{mode}' requires EXTERNAL_AI_ENABLED=true. "
            "External AI is disabled by default and disabled for this build."
        )
        raise ExternalAIEnabledError(msg)


def get_ocr_provider() -> OCRProvider:
    settings = get_settings()
    _guard(settings.ocr_mode)
    if settings.ocr_mode == "tesseract":
        try:
            from app.core.providers.tesseract import TesseractOCRProvider  # type: ignore

            return TesseractOCRProvider()
        except ImportError:
            logger.warning("ocr.fallback_tesseract_unavailable", using="mock")
    return MockOCRProvider()


def get_classifier_provider() -> ClassifierProvider:
    _guard(get_settings().ai_mode)
    return MockClassifierProvider()


def get_llm_provider() -> LLMProvider:
    _guard(get_settings().llm_mode)
    return MockLLMProvider()


def get_embedding_provider() -> EmbeddingProvider:
    _guard(get_settings().ai_mode)
    return MockEmbeddingProvider()


def validate_ai_safety() -> dict:
    """Startup guard assertion: external AI impossible unless explicitly enabled."""
    settings = get_settings()
    if settings.external_ai_enabled:
        # Even if someone sets it true, we only *log* loudly; providers built
        # through this registry still refuse external modes in this build.
        logger.error("ai.external_enabled_flag_set", note="External providers are not shipped")
    for mode in (settings.ai_mode, settings.llm_mode, settings.ocr_mode):
        if mode in ("external", "api", "cloud"):
            _guard(mode)
    return {
        "ai_mode": settings.ai_mode,
        "llm_mode": settings.llm_mode,
        "ocr_mode": settings.ocr_mode,
        "external_ai_enabled": settings.external_ai_enabled,
        "external_possible": False,
    }
