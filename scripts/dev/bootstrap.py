"""Bootstrap: one-command demo setup.

Steps (idempotent):
  1. alembic upgrade head            (schema)
  2. seed synthetic demo KB          (approved, clearly synthetic)
  3. generate synthetic corpus       (PIL page PNGs + GT sidecars + labels)
  4. ingest all documents            (immutable storage + pipeline + evidence)
  5. normalize facts                 (cross-document layer)
  6. run detectors + risk scoring    (findings + explainable scores)
  7. train ML benchmark              (GradientBoosting + SHAP + model card)
  8. run evaluation                  (metrics.json + report.md + charts)

Usage: python scripts/dev/bootstrap.py [--reset] [--skip-eval]
Run from the repo root.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from alembic.config import Config as AlembicConfig  # noqa: E402

from alembic import command as alembic_command  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.logging import configure_logging, get_logger  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import Establishment  # noqa: E402
from app.services.audit.service import record_event  # noqa: E402
from app.services.documents import normalization  # noqa: E402
from app.services.documents.orchestrator import analyze_all  # noqa: E402
from app.services.documents.pipeline import ingest_corpus_document  # noqa: E402
from app.services.documents.synthetic.generator import generate_corpus  # noqa: E402
from app.services.knowledge_base.service import seed_knowledge_base  # noqa: E402

logger = get_logger("bootstrap")


def reset_database() -> None:
    settings = get_settings()
    db_file = settings.database_url.removeprefix("sqlite:///")
    for suffix in ("", "-wal", "-shm"):
        p = Path(db_file + suffix)
        if p.exists():
            p.unlink()
            logger.info("bootstrap.reset_db", removed=str(p))
    # wipe generated corpus artifacts so a fresh --reset regenerates cleanly
    import shutil  # noqa: PLC0415

    storage = Path(settings.storage_path)
    if storage.exists():
        shutil.rmtree(storage)
    storage.mkdir(parents=True, exist_ok=True)


def run_migrations() -> None:
    cfg = AlembicConfig(str(REPO_ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend" / "alembic"))
    alembic_command.upgrade(cfg, "head")
    logger.info("bootstrap.migrations", status="ok")


def seed_users(db) -> None:  # noqa: ANN001
    from app.models import RoleModel, UserModel  # noqa: PLC0415
    from app.security import DEMO_USERS  # noqa: PLC0415
    from app.security.rbac import ROLE_PERMISSIONS  # noqa: PLC0415

    if db.query(UserModel).count() == 0:
        role_ids: dict[str, str] = {}
        for role, perms in ROLE_PERMISSIONS.items():
            rm = RoleModel(name=role.value, description=role.value,
                           permissions_json=sorted(perms))
            db.add(rm)
            db.flush()
            role_ids[role.value] = rm.id
        for user in DEMO_USERS.values():
            db.add(UserModel(username=user.username, full_name=user.full_name,
                             role_id=role_ids[user.role.value]))
        db.commit()
        logger.info("bootstrap.users_seeded", count=len(DEMO_USERS))


def seed_establishments_and_documents(db, total_random: int = 68) -> dict:  # noqa: ANN001
    import json  # noqa: PLC0415

    settings = get_settings()

    if db.query(Establishment).count() > 0:
        logger.info("bootstrap.corpus_exists", skipping="establishments")
        return {"status": "exists"}

    generate_corpus(Path(settings.storage_path), total_random=total_random)
    labels = json.loads((Path(settings.golden_path) / "labels.json").read_text(encoding="utf-8"))

    ingested = 0
    for code, est_label in sorted(labels.items()):
        est = Establishment(
            code=code,
            name=est_label["name"],
            sector="manufacturing",
            district="-",
            state="-",
            employee_count_declared=len(est_label.get("employees", [])),
            registration_number=f"REG/{code}",
            ground_truth_tier=est_label["tier"],
            ground_truth_high_risk=est_label["high_risk"],
        )
        db.add(est)
        db.flush()

        for descriptor in _descriptors_for(settings, code):
            ingest_corpus_document(db, est, descriptor)
            ingested += 1
        normalization.normalize_establishment(db, est.id)
        db.commit()

    logger.info("bootstrap.ingested", documents=ingested, establishments=len(labels))
    return {"status": "seeded", "documents": ingested, "establishments": len(labels)}


def _descriptors_for(settings, code: str) -> list[dict]:  # noqa: ANN001
    """Rebuild ingest descriptors by scanning the generated corpus in storage."""
    import json  # noqa: PLC0415

    root = Path(settings.storage_path) / code
    if not root.exists():
        return []
    labels = json.loads((Path(settings.golden_path) / "labels.json").read_text(encoding="utf-8"))
    noise = labels[code].get("noise_pct", 0)
    descriptors = []
    for png in sorted(root.glob("*.png")):
        gt_path = png.parent / (png.name + ".gt.json")
        gt = json.loads(gt_path.read_text(encoding="utf-8"))
        descriptors.append(
            {
                "doc_type": gt.get("doc_type", "unknown"),
                "period": gt.get("period", ""),
                "image_key": f"{code}/{png.name}",
                "page_number": 1,
                "noise_pct": noise,
            }
        )
    return descriptors


def train_ml_benchmark(db) -> dict:  # noqa: ANN001
    from app.services.anomaly.features import compute_features  # noqa: PLC0415
    from app.services.risk.ml_benchmark import train_benchmark  # noqa: PLC0415

    establishments = db.query(Establishment).order_by(Establishment.code).all()
    feature_rows = [compute_features(db, est) for est in establishments]
    labels = [1 if est.ground_truth_high_risk else 0 for est in establishments]
    codes = [est.code for est in establishments]
    if sum(labels) < 5:
        logger.warning("bootstrap.ml_skipped", positives=sum(labels))
        return {"status": "skipped"}
    metrics = train_benchmark(db, feature_rows, labels, codes)
    logger.info("bootstrap.ml_trained", roc_auc=metrics.get("cv_roc_auc"))
    return metrics


def run_evaluation_scripts() -> dict:
    import importlib  # noqa: PLC0415

    spec = importlib.util.spec_from_file_location(
        "run_evaluation", REPO_ROOT / "scripts" / "eval" / "run_evaluation.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.main()


def main() -> int:
    parser = argparse.ArgumentParser(description="Shram-Drishti AI bootstrap")
    parser.add_argument("--reset", action="store_true", help="wipe database first")
    parser.add_argument("--skip-eval", action="store_true", help="skip evaluation step")
    parser.add_argument("--random", type=int, default=68, help="random establishments count")
    parser.add_argument("--skip-ml", action="store_true", help="skip ML benchmark training")
    args = parser.parse_args()

    started = time.perf_counter()
    configure_logging("INFO", json_output=True)
    settings = get_settings()
    settings.ensure_dirs()

    print("=" * 70)
    print("Shram-Drishti AI - bootstrap")
    print("=" * 70)

    if args.reset:
        reset_database()
        print("[1/7] database reset")
    else:
        print("[1/7] using existing database (use --reset for a fresh one)")

    run_migrations()
    print("[2/7] migrations: OK")

    db = SessionLocal()
    try:
        kb = seed_knowledge_base(db)
        print(f"[3/7] knowledge base: {kb}")
        _ = kb  # (readability)
        seed_users(db)
        result = seed_establishments_and_documents(db, total_random=args.random)
        print(f"[4/7] corpus + pipeline + normalization: {result}")

        analysis = analyze_all(db)
        print(f"[5/7] detectors + risk scoring: {analysis}")

        record_event(
            db,
            actor="bootstrap",
            actor_role="system",
            action="bootstrap.full_run",
            resource_type="system",
            metadata={"establishments": analysis.get("establishments")},
        )
        db.commit()

        if not args.skip_ml:
            ml = train_ml_benchmark(db)
            print(f"[6/7] ML benchmark: {ml.get('status', 'trained')} "
                  f"ROC-AUC(cv)={ml.get('cv_roc_auc', '-')}")
        else:
            print("[6/7] ML benchmark: skipped")

        if not args.skip_eval:
            eval_result = run_evaluation_scripts()
            print(f"[7/7] evaluation report: {eval_result}")
        else:
            print("[7/7] evaluation: skipped")

        db.close()
    except Exception:
        db.close()
        raise

    elapsed = time.perf_counter() - started
    print("=" * 70)
    print(f"BOOTSTRAP COMPLETE in {elapsed:.1f}s")
    print("  API:      uvicorn app.main:app --reload --port 8000   (from backend/)")
    print("             or: python -m uvicorn app.main:app --port 8000")
    print("  Docs:     http://localhost:8000/docs")
    print("  Frontend: cd frontend && npm install && npm run dev -> http://localhost:3000")
    print("  Demo token (inspector): inspector-token-1")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
