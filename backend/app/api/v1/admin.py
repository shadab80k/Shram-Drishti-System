"""Admin API: system info, provider modes, re-run analysis (admin only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.providers.registry import validate_ai_safety
from app.db.session import get_db
from app.security import DEMO_USERS, User, require_permission
from app.services.audit.service import record_event
from app.services.documents.orchestrator import analyze_all

router = APIRouter(prefix="/admin", tags=["admin"])
logger = get_logger("app.api.admin")


@router.get("/system")
def system_info(
    user: User = Depends(require_permission("admin.read")),
) -> dict:
    settings = get_settings()
    guard = validate_ai_safety()
    return {
        "app": settings.app_name,
        "environment": settings.app_env,
        "api_prefix": settings.api_prefix,
        "database": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql",
        "storage_mode": settings.storage_mode,
        "providers": guard,
        "rules_version": settings.rules_version,
        "risk_config_version": settings.risk_config_version,
        "kb_version": settings.kb_version,
        "demo_users": [
            {"username": u.username, "role": u.role.value} for u in DEMO_USERS.values()
        ],
    }


@router.get("/roles")
def roles_info(
    user: User = Depends(require_permission("admin.read")),
) -> dict:
    from app.security.rbac import ROLE_PERMISSIONS  # noqa: PLC0415

    return {
        "roles": [
            {"role": role.value, "permissions": sorted(perms)}
            for role, perms in ROLE_PERMISSIONS.items()
        ],
        "demo_tokens": {
            "inspector": "inspector-token-1",
            "supervisor": "supervisor-token-1",
            "auditor": "auditor-token-1",
            "kb_admin": "kbadmin-token-1",
            "admin": "admin-token-1",
        },
        "note": "Demo tokens only (offline prototype). Production uses SSO.",
    }


@router.post("/rerun-analysis")
def rerun_analysis(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("admin.run_pipeline")),
) -> dict:
    logger.info("admin.rerun_analysis", by=user.username)
    result = analyze_all(db)
    record_event(
        db,
        actor=user.username,
        actor_role=user.role.value,
        action="admin.rerun_analysis",
        resource_type="system",
        metadata=result,
    )
    db.commit()
    return result
