"""Model metadata: model cards and experiment log (MLflow-lite, zero deps)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import TimestampMixin, UUIDMixin


class ModelCard(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "model_card"

    model_name: Mapped[str] = mapped_column(String(80), unique=True)  # risk-ml-benchmark
    model_version: Mapped[str] = mapped_column(String(30), default="1")
    model_type: Mapped[str] = mapped_column(String(80), default="GradientBoostingClassifier")
    purpose: Mapped[str] = mapped_column(String(300), default="")
    training_data_desc: Mapped[str] = mapped_column(String(500), default="")
    feature_names_json: Mapped[list] = mapped_column(JSON, default=list)
    hyperparams_json: Mapped[dict] = mapped_column(JSON, default=dict)
    metrics_json: Mapped[dict] = mapped_column(JSON, default=dict)  # roc_auc, pr_auc...
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    artifact_path: Mapped[str] = mapped_column(String(300), default="")
    limitations_json: Mapped[list] = mapped_column(JSON, default=list)
    ethics_note: Mapped[str] = mapped_column(
        String(500),
        default="Scores guide inspection priority only; never a legal conclusion.",
    )


class ExperimentLog(UUIDMixin, TimestampMixin, Base):
    """Append-only experiment log: one row per training/eval run."""

    __tablename__ = "experiment_log"

    experiment_name: Mapped[str] = mapped_column(String(120))
    run_type: Mapped[str] = mapped_column(String(30), default="training")  # training|eval
    params_json: Mapped[dict] = mapped_column(JSON, default=dict)
    metrics_json: Mapped[dict] = mapped_column(JSON, default=dict)
    dataset_desc: Mapped[str] = mapped_column(String(300), default="")
    notes: Mapped[str] = mapped_column(String(500), default="")
