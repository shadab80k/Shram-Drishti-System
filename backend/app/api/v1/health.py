"""Health, readiness and metrics endpoints.

- /health        : liveness (app boots, config loaded)
- /health/ready  : dependency checks (DB roundtrip, storage writable, guard)
- /metrics       : system counters (documents, findings, risk)
"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_db
from app.services.storage import get_storage

router = APIRouter(tags=["health"])
logger = get_logger("app.health")


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
        "ai_mode": settings.ai_mode,
        "external_ai_enabled": settings.external_ai_enabled,
    }


@router.get("/health/ready")
def readiness(db: Session = Depends(get_db)) -> dict:
    checks: dict[str, str] = {}

    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "fail"

    try:
        storage = get_storage()
        storage.assert_writable()
        checks["storage"] = "ok"
    except Exception:
        checks["storage"] = "fail"

    if checks["database"] != "ok" or checks["storage"] != "ok":
        return {"status": "not_ready", "checks": checks}

    return {
        "status": "ready",
        "checks": checks,
        "ai_mode": get_settings().ai_mode,
    }


@router.get("/metrics")
def metrics(db: Session = Depends(get_db)) -> dict:
    from sqlalchemy import func, select

    from app.models import Document, Establishment, Finding, RiskScore

    def _count(model, *filters):  # noqa: ANN202
        stmt = select(func.count()).select_from(model)
        if filters:
            stmt = stmt.where(*filters)
        return int(db.execute(stmt).scalar() or 0)

    documents = _count(Document)
    establishments = _count(Establishment)
    findings = _count(Finding)
    risk_scores = _count(RiskScore)
    open_findings = _count(
        Finding, Finding.status.in_(["new", "under_review"])
    )

    severity_rows = db.execute(
        select(Finding.severity, func.count()).group_by(Finding.severity)
    ).all()
    type_rows = db.execute(
        select(Finding.finding_type, func.count()).group_by(Finding.finding_type)
    ).all()

    return {
        "counts": {
            "establishments": establishments,
            "documents": documents,
            "findings": findings,
            "open_findings": open_findings,
            "risk_scores": risk_scores,
        },
        "findings_by_severity": {sev: n for sev, n in severity_rows},
        "findings_by_type": {typ: n for typ, n in type_rows},
    }
