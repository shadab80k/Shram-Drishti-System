"""Copilot API: grounded Q&A (deterministic, evidence-linked)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.security import User, require_permission
from app.services.copilot.service import answer_question

router = APIRouter(prefix="/copilot", tags=["copilot"])


class CopilotQuery(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    establishment_id: str | None = None
    finding_id: str | None = None


@router.post("/ask")
def ask(
    query: CopilotQuery,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("copilot.use")),
) -> dict:
    result = answer_question(
        db,
        question=query.question,
        establishment_id=query.establishment_id,
        finding_id=query.finding_id,
    )
    return {
        "question": query.question,
        "answer": result["answer"],
        "grounded": result["grounded"],
        "sources": result["sources"],
        "copilot_note": (
            "The Copilot answers only from verified system records and approved "
            "knowledge-base content. It does not generate legal conclusions."
        ),
    }


@router.get("/suggestions")
def suggestions(
    establishment_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("copilot.use")),
) -> dict:
    return {
        "suggestions": [
            "Why was this establishment flagged?",
            "Show the evidence for these findings",
            "Which records are inconsistent?",
            "What should the inspector verify next?",
            "Summarize this case",
            "Which verified requirement relates to wage registers?",
        ],
        "establishment_id": establishment_id,
    }
