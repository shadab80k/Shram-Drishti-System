"""Pattern-anomaly detector: IsolationForest over the feature store.

Local, offline scikit-learn - no external API (AGENTS.md compliant). The
model is trained (fit) on the whole current establishment population, and
each establishment receives an anomaly score in [0,1]. Establishments above
a configurable threshold get a `pattern_anomaly` finding that lists the
features that pushed the score up (poor-man's local explanation via
deviation from population medians).

The trained model artifact + a model card are persisted under
settings.model_dir.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from joblib import dump
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models import Establishment
from app.services.anomaly.detectors import AnomalySignal
from app.services.anomaly.features import FEATURE_NAMES, compute_features

logger = get_logger("app.pattern")

# Features excluded from the unsupervised pattern model. OCR-quality features
# describe extraction noise, not the establishment's compliance behaviour:
# clustering on them would just re-discover the noisy-OCR tier instead of
# unusual compliance patterns (an information-vs-anomaly separation).
PATTERN_EXCLUDE = {
    "ocr_conf_mean",
    "ocr_conf_min",
    "ocr_conf_below_80_pct",
    "gross_total",       # absolute scale varies with establishment size, not risk
    "epf_base_per_employee",
    "employee_gross_mean",
    "declared_employee_count",
}

PATTERN_FEATURES = [n for n in FEATURE_NAMES if n not in PATTERN_EXCLUDE]

CONTAMINATION = 0.08  # expected fraction of anomalous establishments
ANOMALY_THRESHOLD = 0.72  # reported for reference; flag uses model boundary


class PatternAnomalyModel:
    def __init__(self) -> None:
        self.model = IsolationForest(
            n_estimators=200,
            contamination=CONTAMINATION,
            random_state=42,
        )
        self.scaler = StandardScaler()
        self.medians: dict[str, float] = {}

    def _matrix(self, feature_rows: list[dict[str, float]] | list[dict]) -> np.ndarray:
        return np.array(
            [[row.get(name, 0.0) for name in PATTERN_FEATURES] for row in feature_rows],
            dtype=float,
        )

    def fit(self, feature_rows: list[dict[str, float]]) -> None:
        """Fit on standardized features: without scaling, large-magnitude
        features (wage totals) would dominate the tree splits and bury the
        small-scale anomaly signals (violation rates, EPF ratios)."""
        matrix = self._matrix(feature_rows)
        scaled = self.scaler.fit_transform(matrix)
        self.model.fit(scaled)
        self.medians = {
            name: float(np.median(matrix[:, i])) for i, name in enumerate(PATTERN_FEATURES)
        }

    def score(self, features: dict[str, float]) -> tuple[float, bool, list[str]]:
        """Returns (score in 0..1, is_anomaly, top deviation features)."""
        row = self._matrix([features])
        scaled = self.scaler.transform(row)
        raw = -self.model.decision_function(scaled)[0]  # higher = more anomalous
        # normalize raw score to 0..1 via a sigmoid-ish squash
        score = float(1.0 / (1.0 + np.exp(-(raw * 8.0))))
        # the model's own contamination-parameterized boundary decides the flag;
        # the squashed score is reported for prioritization and risk weighting
        is_anomaly = bool(self.model.predict(scaled)[0] == -1)

        # deviation-based local explanation: features far from population median
        deviations = []
        for name in PATTERN_FEATURES:
            med = self.medians.get(name, 0.0)
            val = features.get(name, 0.0)
            scale = abs(med) if med else 1.0
            deviations.append((abs(val - med) / scale, name))
        deviations.sort(reverse=True)
        top_features = [name for dev, name in deviations[:5] if dev > 0.5]
        return score, is_anomaly, top_features


def run_pattern_anomaly(
    db,
    establishments: list[Establishment],
) -> dict[str, tuple[float, bool, list[str], dict[str, float]]]:
    """Fit the IsolationForest and score every establishment.

    Returns: establishment_id -> (score, is_anomaly, top_features, features)
    """
    feature_rows: list[dict[str, float]] = []
    per_est: list[tuple[Establishment, dict[str, float]]] = []
    for est in establishments:
        feats = compute_features(db, est)
        feature_rows.append(feats)
        per_est.append((est, feats))

    model = PatternAnomalyModel()
    model.fit(feature_rows)

    settings = get_settings()
    model_dir = Path(settings.model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    dump(model.model, model_dir / "isolation_forest.joblib")
    (model_dir / "isolation_forest_card.json").write_text(
        json.dumps(
            {
                "model_name": "pattern-anomaly-isolation-forest",
                "model_type": "IsolationForest",
                "n_estimators": 200,
                "contamination": CONTAMINATION,
                "anomaly_threshold": ANOMALY_THRESHOLD,
                "feature_names": PATTERN_FEATURES,
                "trained_on": f"{len(feature_rows)} establishments",
                "ethics_note": "Score guides inspection prioritization only.",
            },
            indent=1,
        ),
        encoding="utf-8",
    )

    results: dict[str, tuple[float, bool, list[str], dict[str, float]]] = {}
    for est, feats in per_est:
        score, is_anomaly, top = model.score(feats)
        results[est.id] = (score, is_anomaly, top, feats)
    logger.info(
        "pattern.model_fit", establishments=len(establishments), anomalous=sum(
            1 for v in results.values() if v[1]
        )
    )
    return results


def pattern_signals(
    est: Establishment,
    score: float,
    is_anomaly: bool,
    top_features: list[str],
    ocr_conf_mean: float | None = None,
) -> list[AnomalySignal]:
    """Convert IsolationForest output into a Finding signal (hedged language)."""
    if not is_anomaly:
        return []
    pretty = ", ".join(f.replace("_", " ") for f in top_features) or "multiple metrics"
    ocr_note = ""
    if ocr_conf_mean is not None and ocr_conf_mean < 0.85:
        ocr_note = (
            " Note: extraction confidence on this establishment's documents is low "
            f"({ocr_conf_mean:.2f}); poor scan quality alone can produce an unusual profile. "
            "Request better-quality records before drawing conclusions."
        )
    return [
        AnomalySignal(
            finding_type="pattern_anomaly",
            finding_code=f"FD-PATTERN-{est.code}",
            title="Unusual compliance profile across records",
            description=(
                f"The establishment's records show an unusual statistical profile "
                f"(pattern-anomaly score {score:.2f}). Deviating indicators: {pretty}. "
                "This is a statistical observation, not a violation - requires verification."
                + ocr_note
            ),
            severity="medium",
            confidence=round(min(0.9, score), 3),
            rule_code=None,
            requirement_code=None,
            evidence_refs=[],
            recommended_verification=(
                "Review the flagged indicators across the establishment's registers; "
                "confirm with the employer whether conditions changed."
            ),
            entity="ALL",
            detail={
                "score": round(score, 3),
                "top_features": top_features,
                "ocr_conf_mean": round(ocr_conf_mean, 3) if ocr_conf_mean is not None else None,
            },
        )
    ]
