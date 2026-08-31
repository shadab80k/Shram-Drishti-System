"""Inspector feedback service: the human-in-the-loop workflow.

Status transitions on findings + notes are recorded as InspectorFeedback
rows and audit events. AI-generated findings can never silently become final
decisions - every terminal state is explicitly human-attested.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationAppError
from app.core.logging import get_logger
from app.models import FINDING_STATUSES, Finding, InspectorFeedback
from app.services.audit.service import record_event

logger = get_logger("app.feedback")

TERMINAL_DECISIONS = {"verified", "dismissed", "resolved"}
REVIEW_TRANSITIONS = {
    "new": {"under_review", "verified", "dismissed"},
    "under_review": {"verified", "dismissed", "resolved"},
    "verified": {"resolved"},
    "dismissed": set(),
    "resolved": set(),
}


def update_finding_status(
    db: Session,
    finding_id: str,
    new_status: str,
    reviewer: str,
    role: str,
    note: str = "",
    request_id: str = "-",
    is_accurate: bool | None = None,
) -> Finding:
    """Apply a human status transition with validation + audit + feedback row."""
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding", finding_id)
    if new_status not in FINDING_STATUSES:
        raise ValidationAppError(f"Invalid status '{new_status}'. Allowed: {FINDING_STATUSES}")
    allowed = REVIEW_TRANSITIONS.get(finding.status, set())
    if new_status not in allowed:
        raise ValidationAppError(
            f"Cannot move finding from '{finding.status}' to '{new_status}'.",
            details={"from": finding.status, "to": new_status, "allowed": sorted(allowed)},
        )

    old_status = finding.status
    finding.status = new_status
    if new_status in TERMINAL_DECISIONS:
        from app.models.common import utcnow  # noqa: PLC0415

        finding.resolved_by = reviewer  # type: ignore[assignment]
        finding.resolved_at = utcnow()  # type: ignore[assignment]

    db.add(
        InspectorFeedback(
            finding_id=finding_id,
            reviewer=reviewer,
            decision=new_status,
            note=note,
            is_accurate=is_accurate,
        )
    )
    record_event(
        db,
        actor=reviewer,
        actor_role=role,
        action="finding.status_change",
        resource_type="finding",
        resource_id=finding_id,
        request_id=request_id,
        metadata={"from": old_status, "to": new_status, "note": note[:200]},
    )
    db.commit()
    logger.info("feedback.status_change", finding=finding_id, from_=old_status, to=new_status)
    return finding


def add_note(
    db: Session,
    finding_id: str,
    reviewer: str,
    role: str,
    note: str,
    request_id: str = "-",
) -> InspectorFeedback:
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding", finding_id)
    if not note.strip():
        raise ValidationAppError("Note text cannot be empty.")
    feedback = InspectorFeedback(
        finding_id=finding_id, reviewer=reviewer, decision="note", note=note
    )
    db.add(feedback)
    record_event(
        db,
        actor=reviewer,
        actor_role=role,
        action="finding.note_added",
        resource_type="finding",
        resource_id=finding_id,
        request_id=request_id,
        metadata={"note_length": len(note)},
    )
    db.commit()
    return feedback
