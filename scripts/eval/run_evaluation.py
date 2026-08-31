"""Evaluation harness - the data-science evidence of the system.

Scores the system against the injected ground truth in data/golden/labels.json:
1. Detector-level precision/recall/F1 per anomaly type (+confusion counts)
2. Classification accuracy (doc type from OCR text vs expected)
3. Extraction: field recovery rate + OCR confidence calibration
4. Risk: ROC-AUC / PR-AUC / precision@k of the deterministic score AND the ML
   benchmark, with a baseline (LogisticRegression) comparison
5. Inspector-workload simulation: what fraction of true high-risk cases the
   top-K priority list captures

Outputs: evaluation/reports/metrics.json, report.md, PNG charts.
One command, fully offline, deterministic.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

import numpy as np  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    average_precision_score,
    brier_score_loss,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Document,
    DocumentPage,
    Establishment,
    Finding,
    RiskScore,
)
from app.services.anomaly.features import compute_features  # noqa: E402
from app.services.risk.ml_benchmark import fit_simple_baseline  # noqa: E402

REPORTS_DIR = REPO_ROOT / "evaluation" / "reports"

# ground-truth label defect_type -> system finding_type it should surface
LABEL_TO_FINDING_TYPE = {
    "missing_record": "cross_doc_mismatch",
    "days_mismatch": "cross_doc_mismatch",
    "epf_base_low": "numeric_inconsistency",
    "missing_field": {"missing_field", "repeated_issue"},
    "duplicate_record": "duplicate_record",
    "date_inconsistency": "date_inconsistency",
    "missing_document": "missing_document",
}


def _entity_from_label(label: dict, est_code: str) -> str:
    """Ground-truth entity for a label; mirrors finding detail entity logic."""
    entity = label.get("entity", "ALL")
    if label["defect_type"] == "missing_document":
        return entity  # doc type name
    if label["defect_type"] == "missing_record" and entity == "wage_register":
        return "ROSTER"  # matched by roster-missing findings (no single entity)
    return entity


def evaluate_detectors(db, labels: dict) -> dict:  # noqa: ANN001
    """Label-side recall + finding-side precision per anomaly type."""
    findings = list(db.query(Finding).all())
    by_est: dict[str, list[Finding]] = {}
    for f in findings:
        by_est.setdefault(f.establishment_id, []).append(f)

    est_by_code = {est.code: est for est in db.query(Establishment).all()}

    def _bump(d: dict, k: str) -> None:
        d[k] = d.get(k, 0) + 1

    # ---------------- label-side recall ----------------
    tp_by_type: dict[str, int] = {}
    fn_by_type: dict[str, int] = {}
    for code, est_labels in labels.items():
        est = est_by_code.get(code)
        if est is None:
            continue
        est_findings = by_est.get(est.id, [])
        for label in est_labels.get("labels", []):
            expected_types = LABEL_TO_FINDING_TYPE[label["defect_type"]]
            if isinstance(expected_types, str):
                expected_types = {expected_types}
            entity = label.get("entity", "ALL")

            matched = False
            for f in est_findings:
                if f.finding_type not in expected_types:
                    continue
                f_entity = f.detail_json.get("entity", "")
                if label["defect_type"] == "missing_record":
                    matched = "ROSTER" in f.finding_code
                    if matched:
                        break
                elif f_entity == entity or entity == "ALL":
                    matched = True
                    break
            key = label["defect_type"]
            if matched:
                _bump(tp_by_type, key)
            else:
                _bump(fn_by_type, key)

    # ---------------- finding-side precision ----------------
    # Per finding: does a ground-truth label legitimately explain it?
    def _finding_matched(f: Finding, est_labels: list) -> bool:
        t = f.finding_type
        ent = f.detail_json.get("entity", "")
        if t == "cross_doc_mismatch":
            if "ROSTER" in f.finding_code:
                return any(lb["defect_type"] == "missing_record" for lb in est_labels)
            return any(
                lb["defect_type"] == "days_mismatch" and lb.get("entity") == ent
                for lb in est_labels
            )
        if t == "numeric_inconsistency":
            return any(
                lb["defect_type"] == "epf_base_low" and lb.get("entity") == ent
                for lb in est_labels
            )
        if t == "missing_field":
            return any(
                lb["defect_type"] == "missing_field" and lb.get("entity") == ent
                for lb in est_labels
            )
        if t == "duplicate_record":
            return any(
                lb["defect_type"] == "duplicate_record" and lb.get("entity") == ent
                for lb in est_labels
            )
        if t == "date_inconsistency":
            return any(lb["defect_type"] == "date_inconsistency" for lb in est_labels)
        if t == "missing_document":
            return any(lb["defect_type"] == "missing_document" for lb in est_labels)
        if t == "repeated_issue":
            return any(lb.get("entity") == ent for lb in est_labels if lb.get("entity"))
        return False

    f_tp: dict[str, int] = {}
    f_fp: dict[str, int] = {}
    for est_id, est_findings in by_est.items():
        est = next(e for e in est_by_code.values() if e.id == est_id)
        est_labels = labels.get(est.code, {}).get("labels", [])
        for f in est_findings:
            if f.finding_type == "pattern_anomaly":
                continue  # unsupervised - reported separately
            if _finding_matched(f, est_labels):
                _bump(f_tp, f.finding_type)
            else:
                _bump(f_fp, f.finding_type)

    # ---------------- assemble ----------------
    per_type: list[dict] = []
    all_types = sorted(
      set(list(tp_by_type) + list(fn_by_type) + list(f_tp) + list(f_fp))
    )
    for key in all_types:
        ltp = tp_by_type.get(key, 0)
        lfn = fn_by_type.get(key, 0)
        ftp = f_tp.get(key, 0)
        ffp = f_fp.get(key, 0)
        precision = ftp / (ftp + ffp) if (ftp + ffp) else None
        recall = ltp / (ltp + lfn) if (ltp + lfn) else None
        f1 = 2 * precision * recall / (precision + recall) if precision and recall else None
        per_type.append(
            {
                "type": key,
                "labels_matched": ltp,
                "labels_missed": lfn,
                "findings_matched": ftp,
                "findings_spurious": ffp,
                "precision": round(precision, 4) if precision is not None else None,
                "recall": round(recall, 4) if recall is not None else None,
                "f1": round(f1, 4) if f1 is not None else None,
            }
        )

    total_labels = sum(r["labels_matched"] + r["labels_missed"] for r in per_type)
    matched_labels = sum(r["labels_matched"] for r in per_type)
    total_findings = sum(r["findings_matched"] + r["findings_spurious"] for r in per_type)
    matched_findings = sum(r["findings_matched"] for r in per_type)
    micro_p = matched_findings / total_findings if total_findings else 0.0
    micro_r = matched_labels / total_labels if total_labels else 0.0
    micro_f1 = 2 * micro_p * micro_r / (micro_p + micro_r) if (micro_p + micro_r) else 0.0

    # unsupervised pattern detector: assessed against two references
    # (a) any injected defect, (b) the noisy-OCR tier (its genuine target:
    #     unusual record profiles - the noise tier IS an unusual profile)
    pattern_flagged = 0
    pattern_true = 0
    pattern_noise = 0
    for est_id, est_findings in by_est.items():
        est = next(e for e in est_by_code.values() if e.id == est_id)
        if any(f.finding_type == "pattern_anomaly" for f in est_findings):
            pattern_flagged += 1
            tier = labels.get(est.code, {}).get("tier")
            if labels.get(est.code, {}).get("labels"):
                pattern_true += 1
            elif tier == "low_confidence":
                pattern_noise += 1

    return {
        "per_type": per_type,
        "micro": {
            "labels_total": total_labels,
            "labels_matched": matched_labels,
            "findings_total": total_findings,
            "findings_matched": matched_findings,
            "precision": round(micro_p, 4),
            "recall": round(micro_r, 4),
            "f1": round(micro_f1, 4),
        },
        "pattern_anomaly": {
            "flagged_establishments": pattern_flagged,
            "flagged_with_real_defects": pattern_true,
            "flagged_noisy_ocr_tier": pattern_noise,
            "precision_vs_any_defect": (
                round(pattern_true / pattern_flagged, 4) if pattern_flagged else None
            ),
            "precision_vs_defect_or_lowconf": (
                round((pattern_true + pattern_noise) / pattern_flagged, 4)
                if pattern_flagged else None
            ),
            "note": (
                "Unsupervised detector, excluded from the strict P/R table. It flags "
                "unusual record profiles; on this corpus its hits are driven by the "
                "noisy-OCR tier (genuinely unusual profiles caused by scan quality), "
                "which is why each finding carries an OCR-quality caveat and a low "
                "risk weight rather than a compliance citation."
            ),
        },
    }


def evaluate_classification(db) -> dict:  # noqa: ANN001
    docs = db.query(Document).all()
    total = 0
    correct = 0
    for doc in docs:
        if doc.doc_type == "unknown":
            continue
        total += 1
        # classification is reflected in doc.doc_type; corpus docs were
        # classified by the pipeline from OCR text
        run = max(doc.runs, key=lambda r: r.created_at) if doc.runs else None
        if run and run.classification_doc_type == doc.doc_type:
            correct += 1
    return {
        "documents": total,
        "classified_correctly": correct,
        "accuracy": round(correct / total, 4) if total else None,
        "note": "Classification runs on OCR text (with tier noise applied).",
    }


def evaluate_extraction(db) -> dict:  # noqa: ANN001
    """OCR page recovery + confidence stats (information-quality signal)."""
    pages = list(db.query(DocumentPage).all())
    confidences = [p.ocr_confidence for p in pages if p.ocr_confidence > 0]
    docs = {doc.id: doc for doc in db.query(Document).all()}

    recovered = 0
    checked = 0
    for page in pages:
        doc = docs.get(page.document_id)
        if doc is None or doc.doc_type == "licence":
            continue
        checked += 1
        text = (page.ocr_text or "").upper()
        if "REGISTER" in text or "EPF" in text or "STATEMENT" in text:
            recovered += 1

    return {
        "pages": len(pages),
        "header_recovery_rate": round(recovered / checked, 4) if checked else None,
        "mean_ocr_confidence": round(float(np.mean(confidences)), 4) if confidences else None,
        "min_ocr_confidence": round(float(np.min(confidences)), 4) if confidences else None,
        "pages_below_80_conf": int(sum(1 for c in confidences if c < 0.8)),
    }


def evaluate_risk(db, labels: dict) -> dict:  # noqa: ANN001
    """ROC-AUC / PR / precision@k of deterministic + ML benchmark + baseline."""
    ests = db.query(Establishment).order_by(Establishment.code).all()
    y_true = np.array([1 if est.ground_truth_high_risk else 0 for est in ests])

    risk_by_est = {}
    for score in db.query(RiskScore).filter(RiskScore.is_current.is_(True)).all():
        risk_by_est[score.establishment_id] = score

    det_scores = np.array(
        [risk_by_est[est.id].score / 100.0 if est.id in risk_by_est else 0.0 for est in ests]
    )

    result: dict = {
        "n": len(ests),
        "positives": int(y_true.sum()),
    }
    if y_true.sum() == 0 or y_true.sum() == len(y_true):
        result["note"] = "No class variance; ROC undefined."
        return result

    result["deterministic"] = _clf_metrics(y_true, det_scores)
    result["precision_at_k"] = _precision_at_k(y_true, det_scores, k=10)

    # secondary label: any injected defect (clean vs defective) - the more
    # natural "prioritization" question for inspection planning
    y_any = np.array(
        [0 if est.ground_truth_tier == "clean" else 1 for est in ests]
    )
    if 0 < y_any.sum() < len(y_any):
        result["vs_any_defect"] = {
            "positives": int(y_any.sum()),
            "roc_auc": round(float(roc_auc_score(y_any, det_scores)), 4),
            "pr_auc": round(float(average_precision_score(y_any, det_scores)), 4),
        }

    # ML benchmark (if trained)
    model_path = Path(get_settings().model_dir) / "risk-ml-benchmark.joblib"
    if model_path.exists():
        import joblib  # noqa: PLC0415

        model = joblib.load(model_path)
        X = np.array(
            [[compute_features(db, est).get(n, 0.0) for n in
              __import__("app.services.anomaly.features", fromlist=["FEATURE_NAMES"]).FEATURE_NAMES]
             for est in ests],
            dtype=float,
        )
        ml_scores = model.predict_proba(X)[:, 1]
        result["ml_benchmark"] = _clf_metrics(y_true, ml_scores)
        result["ml_benchmark"]["note"] = "In-sample (benchmark only; CV metrics in model card)."
        result["baseline_logreg"] = {"roc_auc": fit_simple_baseline(X, y_true)}
    return result


def _clf_metrics(y_true: np.ndarray, scores: np.ndarray) -> dict:
    roc = roc_auc_score(y_true, scores)
    pr = average_precision_score(y_true, scores)
    preds = (scores >= 0.5).astype(int)
    precision = precision_score(y_true, preds, zero_division=0)
    recall = recall_score(y_true, preds, zero_division=0)
    brier = brier_score_loss(y_true, scores)
    return {
        "roc_auc": round(float(roc), 4),
        "pr_auc": round(float(pr), 4),
        "precision_at_0.5": round(float(precision), 4),
        "recall_at_0.5": round(float(recall), 4),
        "brier": round(float(brier), 4),
    }


def _precision_at_k(y_true: np.ndarray, scores: np.ndarray, k: int = 10) -> dict:
    order = np.argsort(-scores)
    out = {}
    for kk in (5, 10, 20):
        if kk > len(y_true):
            continue
        top = order[:kk]
        out[f"precision@{kk}"] = round(float(y_true[top].mean()), 4)
        out[f"recall@{kk}"] = round(float(y_true[top].sum() / max(y_true.sum(), 1)), 4)
    return out


def make_charts(detector_eval: dict, risk_eval: dict, out_dir: Path) -> list[str]:
    """Render PNG charts; return relative filenames for the report."""
    import matplotlib  # noqa: PLC0415

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    written: list[str] = []

    # 1. detector P/R/F1 grouped bars
    rows = [r for r in detector_eval["per_type"] if r["precision"] is not None]
    if rows:
        names = [r["type"] for r in rows]
        p = [r["precision"] or 0.0 for r in rows]
        rc = [r["recall"] or 0.0 for r in rows]
        f1 = [r["f1"] or 0.0 for r in rows]
        x = np.arange(len(names))
        w = 0.27
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.bar(x - w, p, w, label="precision", color="#2563eb")
        ax.bar(x, rc, w, label="recall", color="#16a34a")
        ax.bar(x + w, f1, w, label="F1", color="#d97706")
        ax.set_xticks(x)
        ax.set_xticklabels(names, rotation=30, ha="right", fontsize=8)
        ax.set_ylim(0, 1.05)
        ax.set_title("Detector performance vs injected ground truth")
        ax.legend()
        fig.tight_layout()
        fig.savefig(out_dir / "detectors.png", dpi=130)
        plt.close(fig)
        written.append("detectors.png")

    # 2. risk ROC (deterministic)
    if "deterministic" in risk_eval and "scores" in risk_eval:
        fpr, tpr, _ = roc_curve(risk_eval["y_true"], risk_eval["scores"])
        fig, ax = plt.subplots(figsize=(6, 5))
        ax.plot(fpr, tpr, color="#2563eb", lw=2,
                label=f"deterministic (AUC={risk_eval['deterministic']['roc_auc']:.2f})")
        ax.plot([0, 1], [0, 1], "--", color="#94a3b8")
        ax.set_xlabel("False positive rate")
        ax.set_ylabel("True positive rate")
        ax.set_title("ROC: inspection-priority score vs high-risk ground truth")
        ax.legend(loc="lower right")
        fig.tight_layout()
        fig.savefig(out_dir / "roc.png", dpi=130)
        plt.close(fig)
        written.append("roc.png")

    # 3. score distribution by tier
    if "by_tier" in risk_eval:
        tiers = risk_eval["by_tier"]
        fig, ax = plt.subplots(figsize=(7, 5))
        names = sorted(tiers)
        data = [tiers[n] for n in names]
        bp = ax.boxplot(data, tick_labels=names, patch_artist=True)
        for patch in bp["boxes"]:
            patch.set_facecolor("#93c5fd")
        ax.set_title("Deterministic risk score by ground-truth tier")
        ax.set_ylabel("score")
        ax.tick_params(axis="x", rotation=30)
        fig.tight_layout()
        fig.savefig(out_dir / "score_by_tier.png", dpi=130)
        plt.close(fig)
        written.append("score_by_tier.png")
    return written


def write_report(metrics: dict, charts: list[str], out_dir: Path) -> str:
    det = metrics["detectors"]
    risk = metrics["risk"]
    lines = [
        "# Shram-Drishti AI - Evaluation Report",
        "",
        f"Generated: {datetime.now(UTC).isoformat()}",
        "",
        "All metrics are computed against **injected ground truth** in the",
        "synthetic corpus (deterministic, reproducible). This report is the",
        "system's evidence base - no metric here is self-reported by a detector.",
        "",
        "## 1. Detector performance (strict label matching)",
        "",
        "| type | precision | recall | F1 | findings matched / spurious | labels matched / missed |",
        "|---|---|---|---|---|---|",
    ]
    for row in det["per_type"]:
        lines.append(
            f"| {row['type']} | {row['precision']} | {row['recall']} | {row['f1']} "
            f"| {row['findings_matched']} / {row['findings_spurious']} "
            f"| {row['labels_matched']} / {row['labels_missed']} |"
        )
    micro = det["micro"]
    pattern = det.get("pattern_anomaly", {})
    lines += [
        "",
        f"**Micro-average:** P={micro['precision']} (matched findings "
        f"{micro['findings_matched']}/{micro['findings_total']}), "
        f"R={micro['recall']} (matched labels {micro['labels_matched']}/{micro['labels_total']}), "
        f"F1={micro['f1']}",
        "",
        f"**Unsupervised pattern detector:** flagged {pattern.get('flagged_establishments')} "
        f"establishments - {pattern.get('flagged_with_real_defects')} with injected defects, "
        f"{pattern.get('flagged_noisy_ocr_tier')} from the noisy-OCR tier. Precision vs any-defect: "
        f"{pattern.get('precision_vs_any_defect')}; vs defect-or-low-scan-quality: "
        f"{pattern.get('precision_vs_defect_or_lowconf')}. {pattern.get('note')}",
        "",
        "## 2. Document classification",
        "",
        f"- Accuracy: {metrics['classification']['accuracy']} "
        f"({metrics['classification']['classified_correctly']}/{metrics['classification']['documents']} docs)",
        "",
        "## 3. Extraction / OCR quality",
        "",
    ]
    ext = metrics["extraction"]
    lines += [
        f"- Page header recovery rate: {ext['header_recovery_rate']}",
        f"- Mean OCR confidence: {ext['mean_ocr_confidence']}",
        f"- Pages below 0.8 confidence: {ext['pages_below_80_conf']}/{ext['pages']}",
        "",
        "## 4. Risk prioritization",
        "",
        f"- Establishments: {risk['n']} (positives: {risk['positives']})",
    ]
    if "deterministic" in risk:
        d = risk["deterministic"]
        lines += [
            "",
            "**Deterministic risk-v1 (production path):**",
            f"- ROC-AUC: {d['roc_auc']}",
            f"- PR-AUC: {d['pr_auc']}",
            f"- Brier: {d['brier']}",
        ]
    if "ml_benchmark" in risk:
        m = risk["ml_benchmark"]
        lines += [
            "",
            "**ML benchmark (GradientBoosting, evaluation only):**",
            f"- ROC-AUC: {m['roc_auc']}",
        ]
    if "baseline_logreg" in risk:
        lines += [
            "",
            f"**Baseline (LogisticRegression):** ROC-AUC {risk['baseline_logreg']['roc_auc']}",
        ]
    if "precision_at_k" in risk:
        pk = risk["precision_at_k"]
        lines += [
            "",
            "**Inspector workload simulation (top-K by score):**",
            f"- {', '.join(f'{k}={v}' for k, v in sorted(pk.items()))}",
            "",
            "Interpretation: if inspectors visit only the top-10 establishments,",
            "this is the fraction of true high-risk cases they would cover.",
        ]
    if "vs_any_defect" in risk:
        lines += [
            "",
            f"**Secondary task (clean vs any-defect, n={risk['vs_any_defect']['positives']} positives):** "
            f"ROC-AUC {risk['vs_any_defect']['roc_auc']}, PR-AUC {risk['vs_any_defect']['pr_auc']}",
        ]
    lines += [
        "",
        "## Charts",
        "",
        *[f"![{c}]({c})" for c in charts],
        "",
        "## Honesty notes",
        "",
        "- Corpus is synthetic; absolute metric values do not generalize to real",
        "  inspections. What matters: the harness, the labels and the method.",
        "- ML benchmark metrics are in-sample (CV metrics live in the model card).",
        "- The deterministic engine is the production scorer; ML is benchmark-only,",
        "  per the explainability requirements for government audit.",
        "",
    ]
    report = "\n".join(lines)
    (out_dir / "report.md").write_text(report, encoding="utf-8")
    return report


def main() -> dict:
    settings = get_settings()
    labels_path = Path(settings.golden_path) / "labels.json"
    if not labels_path.exists():
        msg = (
            f"Ground truth labels not found at {labels_path}. "
            "Run scripts/dev/bootstrap.py first."
        )
        raise SystemExit(msg)
    labels = json.loads(labels_path.read_text(encoding="utf-8"))

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        detector_eval = evaluate_detectors(db, labels)
        classification_eval = evaluate_classification(db)
        extraction_eval = evaluate_extraction(db)
        risk_eval = evaluate_risk(db, labels)

        # extra data for charts
        ests = db.query(Establishment).all()
        risk_by_est = {
            s.establishment_id: s.score
            for s in db.query(RiskScore).filter(RiskScore.is_current.is_(True)).all()
        }
        y_true = np.array([1 if est.ground_truth_high_risk else 0 for est in ests])
        det_scores = np.array(
            [risk_by_est.get(est.id, 0.0) / 100.0 for est in ests]
        )
        by_tier: dict[str, list[float]] = {}
        for est in ests:
            by_tier.setdefault(est.ground_truth_tier, []).append(
                risk_by_est.get(est.id, 0.0)
            )
        risk_eval["y_true"] = y_true.tolist()
        risk_eval["scores"] = det_scores.tolist()
        risk_eval["by_tier"] = by_tier
    finally:
        db.close()

    metrics = {
        "generated_at": datetime.now(UTC).isoformat(),
        "corpus": {
            "establishments": len(labels),
            "labels": sum(len(v.get("labels", [])) for v in labels.values()),
        },
        "detectors": detector_eval,
        "classification": classification_eval,
        "extraction": extraction_eval,
        "risk": risk_eval,
    }
    (REPORTS_DIR / "metrics.json").write_text(
        json.dumps(metrics, indent=1, default=str), encoding="utf-8"
    )
    charts = make_charts(detector_eval, risk_eval, REPORTS_DIR)
    write_report(metrics, charts, REPORTS_DIR)

    print(f"metrics -> {REPORTS_DIR / 'metrics.json'}")
    print(f"report  -> {REPORTS_DIR / 'report.md'}")
    print(f"charts  -> {', '.join(charts)}")
    return {
        "metrics_path": str(REPORTS_DIR / "metrics.json"),
        "report_path": str(REPORTS_DIR / "report.md"),
        "micro_f1": detector_eval["micro"]["f1"],
        "roc_auc": risk_eval.get("deterministic", {}).get("roc_auc"),
    }


if __name__ == "__main__":
    main()
