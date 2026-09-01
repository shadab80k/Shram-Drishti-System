"""FastAPI application factory for Shram-Drishti AI."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import (
    admin,
    audit,
    copilot,
    documents,
    establishments,
    findings,
    health,
    knowledge_base,
    risk,
    storage,
)
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import RequestIDMiddleware, configure_logging, get_logger
from app.core.providers.registry import validate_ai_safety
from app.core.rate_limit import RateLimitMiddleware
from app.core.security_headers import SecurityHeadersMiddleware


@asynccontextmanager
async def _lifespan(_: FastAPI):
    yield
    # audit B-2: stop background workers cleanly on shutdown
    from app.tasks import dispose_runner

    dispose_runner(wait=False)


def create_app() -> FastAPI:
    settings = get_settings()
    settings.ensure_dirs()
    configure_logging(level=settings.log_level, json_output=settings.log_json)

    app = FastAPI(
        title=settings.app_name,
        description=(
            "Explainable, evidence-grounded decision-support for labour-code "
            "compliance inspection prioritization. AI decision-support, not "
            "decision-maker. Runs fully offline with mock/local providers; "
            "knowledge base content is synthetic demo content."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(RateLimitMiddleware)
    # outermost so every response - including error envelopes - is hardened
    app.add_middleware(SecurityHeadersMiddleware)

    install_error_handlers(app)

    prefix = settings.api_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(establishments.router, prefix=prefix)
    app.include_router(findings.router, prefix=prefix)
    app.include_router(documents.router, prefix=prefix)
    app.include_router(storage.router, prefix=prefix)
    app.include_router(risk.router, prefix=prefix)
    app.include_router(knowledge_base.router, prefix=prefix)
    app.include_router(copilot.router, prefix=prefix)
    app.include_router(audit.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)

    guard = validate_ai_safety()
    # audits D-9 + S-4: refuse unsafe production config; log non-fatal warnings
    warnings = settings.validate_production()
    if warnings:
        get_logger("app.startup").warning("startup.config_warnings", warnings=warnings)
    get_logger("app.startup").info(
        "startup",
        ai_mode=guard["ai_mode"],
        external_ai_enabled=guard["external_ai_enabled"],
        database="sqlite" if settings.database_url.startswith("sqlite") else "postgres",
    )
    return app


app = create_app()
