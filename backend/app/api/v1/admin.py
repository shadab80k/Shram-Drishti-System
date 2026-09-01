"""Admin API: system info, provider modes, re-run analysis (admin only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.core.logging import get_logger, get_request_id
from app.core.providers.registry import validate_ai_safety
from app.db.session import SessionLocal, get_db
from app.security import DEMO_USERS, User, require_permission
from app.services.audit.service import record_event
from app.services.documents.orchestrator import analyze_all
from app.tasks import get_runner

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

    settings = get_settings()
    return {
        "roles": [
            {"role": role.value, "permissions": sorted(perms)}
            for role, perms in ROLE_PERMISSIONS.items()
        ],
        "demo_tokens": {
            "inspector": settings.demo_token_list[0],
            "supervisor": settings.demo_token_list[1],
            "auditor": settings.demo_token_list[2],
            "kb_admin": settings.demo_token_list[3],
            "admin": settings.demo_token_list[4],
        },
        "note": "Demo tokens only (offline prototype, rotatable via DEMO_TOKENS). Production uses SSO.",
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
        request_id=get_request_id(),
        metadata=result,
    )
    db.commit()
    return result


ANALYSIS_LOCK_KEY = "pipeline:analyze_all"


def _run_analysis_job() -> dict:
    """Worker-thread body: own session, own transaction per establishment."""
    db = SessionLocal()
    try:
        result = analyze_all(db)
        record_event(
            db,
            actor="system",
            actor_role="admin",
            action="admin.rerun_analysis_async",
            resource_type="system",
            request_id="-",
            metadata=result,
        )
        db.commit()
        return result
    finally:
        db.close()


@router.post("/rerun-analysis/async", status_code=202)
def rerun_analysis_async(
    user: User = Depends(require_permission("admin.run_pipeline")),
) -> dict:
    """Submit the full analysis pass as a background job (audit B-2).

    Returns immediately with a job id. The keyed pipeline lock makes a
    concurrent duplicate run impossible: the second submission's job comes
    back as 'skipped' (and a request arriving while the lock is held is
    answered without enqueueing at all). Poll /api/v1/admin/jobs/{job_id}.
    """
    runner = get_runner()
    if runner.is_lock_held(ANALYSIS_LOCK_KEY):
        return {
            "status": "already_running",
            "job_id": None,
            "note": "An analysis run is already in progress; poll /admin/jobs.",
        }

    job = runner.submit(_run_analysis_job, key=ANALYSIS_LOCK_KEY, background=True)
    logger.info("admin.rerun_analysis_async", by=user.username, job_id=job.id)
    return {
        "status": job.status,
        "job_id": job.id,
        "note": "Poll /api/v1/admin/jobs/{job_id} for status and result.",
    }


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    user: User = Depends(require_permission("admin.read")),
) -> dict:
    job = get_runner().get_job(job_id)
    if job is None:
        raise NotFoundError("Job", job_id)
    return {
        "id": job.id,
        "key": job.key,
        "status": job.status,
        "error": job.error,
        "result": job.result if job.status == "completed" else None,
    }
