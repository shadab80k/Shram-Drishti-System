"""ML risk benchmark: supervised GradientBoosting on the feature store.

Role in the architecture: a BENCHMARK, not the production path. The
deterministic risk-v1 engine stays the official scorer (auditable,
government-safe). This model is trained on ground-truth labels to answer:
"how much signal do the engineered features carry?" - and is evaluated
against the deterministic score in the report (ROC-AUC, PR-AUC).

Explainability: SHAP global + local (with permutation-importance fallback).

Artifacts: model joblib + model_card.json + experiment log rows.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from joblib import dump
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models import ExperimentLog, ModelCard
from app.services.anomaly.features import FEATURE_NAMES

logger = get_logger("app.ml_benchmark")

MODEL_NAME = "risk-ml-benchmark"
HYPERPARAMS = {
    "model_type": "GradientBoostingClassifier",
    "n_estimators": 150,
    "max_depth": 3,
    "learning_rate": 0.08,
    "random_state": 42,
}
ETHICS_NOTE = (
    "Benchmark model for evaluation only. Official risk scores come from the "
    "deterministic risk-v1 engine. Scores guide inspection priority, never legal guilt."
)
LIMITATIONS = [
    "Trained on synthetic generated data with injected defects - not real inspection outcomes.",
    "Small population (~80 establishments); cross-validated metrics are indicative only.",
    "Class imbalance: high-risk tier is a minority class.",
    "Not calibrated for absolute probabilities; rank-ordering use only.",
]


def build_model() -> Pipeline:
    return Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "clf",
                GradientBoostingClassifier(
                    n_estimators=HYPERPARAMS["n_estimators"],
                    max_depth=HYPERPARAMS["max_depth"],
                    learning_rate=HYPERPARAMS["learning_rate"],
                    random_state=HYPERPARAMS["random_state"],
                ),
            ),
        ]
    )


def train_benchmark(
    db,
    feature_rows: list[dict[str, float]],
    labels: list[int],
    establishment_codes: list[str],
) -> dict:
    """Train, cross-validate, persist artifacts. Returns metrics dict."""
    settings = get_settings()
    model_dir = Path(settings.model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)

    X = np.array(
        [[row.get(name, 0.0) for name in FEATURE_NAMES] for row in feature_rows],
        dtype=float,
    )
    y = np.array(labels, dtype=int)

    metrics: dict[str, Any] = {"n_samples": len(y), "n_positive": int(y.sum())}

    # --- cross-validated out-of-fold probabilities --------------------------
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    if len(np.unique(y)) < 2 or y.sum() < 5:
        metrics["skipped"] = "insufficient class balance for CV"
        logger.warning("ml_benchmark.skipped", n_positive=int(y.sum()))
        return metrics

    oof_proba = cross_val_predict(
        build_model(), X, y, cv=cv, method="predict_proba"
    )[:, 1]
    metrics["cv_roc_auc"] = round(float(roc_auc_score(y, oof_proba)), 4)
    metrics["cv_pr_auc"] = round(float(average_precision_score(y, oof_proba)), 4)
    metrics["cv_brier"] = round(float(brier_score_loss(y, oof_proba)), 4)
    preds = (oof_proba >= 0.5).astype(int)
    metrics["cv_precision"] = round(float(precision_score(y, preds, zero_division=0)), 4)
    metrics["cv_recall"] = round(float(recall_score(y, preds, zero_division=0)), 4)
    metrics["cv_f1"] = round(float(f1_score(y, preds, zero_division=0)), 4)

    # --- final fit on all data ---------------------------------------------
    model = build_model()
    model.fit(X, y)
    artifact_path = model_dir / f"{MODEL_NAME}.joblib"
    dump(model, artifact_path)

    # --- SHAP global importance (fallback: permutation) -----------------------
    explanation = _explain_global(model, X)
    (model_dir / f"{MODEL_NAME}_shap.json").write_text(
        json.dumps(explanation, indent=1), encoding="utf-8"
    )

    # --- model card + experiment log ----------------------------------------
    existing = (
        db.query(ModelCard).filter(ModelCard.model_name == MODEL_NAME).one_or_none()
    )
    if existing is None:
        card = ModelCard(model_name=MODEL_NAME)
        db.add(card)
    else:
        card = existing  # type: ignore[assignment]
    card.model_version = "1"
    card.model_type = str(HYPERPARAMS["model_type"])
    card.purpose = (
        "Benchmark the discriminative signal of establishment features vs the "
        "deterministic risk engine; not used for official scoring."
    )
    card.training_data_desc = (
        f"Synthetic corpus: {len(y)} establishments, "
        f"{len(FEATURE_NAMES)} engineered features, ground-truth tier labels."
    )
    card.feature_names_json = FEATURE_NAMES  # type: ignore[assignment]
    card.hyperparams_json = HYPERPARAMS  # type: ignore[assignment]
    card.metrics_json = metrics  # type: ignore[assignment]
    card.trained_at = datetime.now(UTC)  # type: ignore[assignment]
    card.artifact_path = str(artifact_path)
    card.limitations_json = LIMITATIONS  # type: ignore[assignment]
    card.ethics_note = ETHICS_NOTE

    db.add(
        ExperimentLog(
            experiment_name=f"{MODEL_NAME}-training",
            run_type="training",
            params_json=HYPERPARAMS,
            metrics_json=metrics,
            dataset_desc=f"synthetic corpus, n={len(y)}, positives={int(y.sum())}",
            notes="5-fold stratified CV, out-of-fold probabilities for metrics.",
        )
    )
    db.commit()

    logger.info("ml_benchmark.trained", **metrics)
    return {**metrics, "explanation": explanation, "establishments": establishment_codes[:5]}


def predict_benchmark(model: Pipeline, features: dict[str, float]) -> float:
    row = np.array([[features.get(n, 0.0) for n in FEATURE_NAMES]], dtype=float)
    return float(model.predict_proba(row)[0, 1])


def _explain_global(model: Pipeline, X: np.ndarray) -> dict:
    """SHAP global importance with sklearn permutation fallback."""
    try:
        import shap

        explainer = shap.TreeExplainer(model.named_steps["clf"])
        shap_values = explainer.shap_values(X)
        if isinstance(shap_values, list):
            shap_values = shap_values[-1]
        mean_abs = np.abs(shap_values).mean(axis=0)
        ranked = sorted(
            zip(FEATURE_NAMES, mean_abs.tolist(), strict=True),
            key=lambda pair: -pair[1],
        )
        return {
            "method": "shap_tree",
            "top_features": [
                {"feature": name, "mean_abs_shap": round(val, 5)} for name, val in ranked[:15]
            ],
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("ml_benchmark.shap_fallback", error=str(exc)[:200])
        from sklearn.inspection import permutation_importance

        result = permutation_importance(
            model, X, (model.predict(X) >= 0.5).astype(int), n_repeats=5, random_state=42
        )
        ranked = sorted(
            zip(FEATURE_NAMES, result.importances_mean.tolist(), strict=True),
            key=lambda pair: -pair[1],
        )
        return {
            "method": "permutation_importance_fallback",
            "top_features": [
                {"feature": name, "importance": round(val, 5)} for name, val in ranked[:15]
            ],
        }


def explain_local(model: Pipeline, features: dict[str, float]) -> dict:
    """Local explanation for one establishment (SHAP waterfall data)."""
    row = np.array([[features.get(n, 0.0) for n in FEATURE_NAMES]], dtype=float)
    try:
        import shap

        explainer = shap.TreeExplainer(model.named_steps["clf"])
        shap_values = explainer.shap_values(row)
        if isinstance(shap_values, list):
            shap_values = shap_values[-1]
        pairs = sorted(
            zip(FEATURE_NAMES, shap_values[0].tolist(), strict=True),
            key=lambda p: -abs(p[1]),
        )
        return {
            "method": "shap_tree",
            "top_contributors": [
                {"feature": n, "shap": round(v, 5)} for n, v in pairs[:8]
            ],
        }
    except Exception:  # noqa: BLE001
        return {"method": "unavailable", "top_contributors": []}


def fit_simple_baseline(X: np.ndarray, y: np.ndarray) -> float:
    """LogisticRegression baseline ROC-AUC for the comparison table."""
    if len(np.unique(y)) < 2:
        return 0.5
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof = cross_val_predict(
        Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=500))]),
        X,
        y,
        cv=cv,
        method="predict_proba",
    )[:, 1]
    return round(float(roc_auc_score(y, oof)), 4)
