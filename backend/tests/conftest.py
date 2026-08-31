"""Shared pytest fixtures: isolated temp DB, storage, seeded session."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "backend"))

# Isolate every test run from the developer's real DB/storage before any
# app import touches settings.
_TMP = REPO_ROOT / "data" / "test_tmp"
if _TMP.exists():
    shutil.rmtree(_TMP)  # fresh test storage (immutable objects collide otherwise)
_TMP.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["STORAGE_PATH"] = str(_TMP / "storage")
os.environ["GOLDEN_PATH"] = str(_TMP / "golden")
os.environ["MODEL_DIR"] = str(_TMP / "models")
os.environ["EXTERNAL_AI_ENABLED"] = "false"
os.environ["AI_MODE"] = "mock"

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402

get_settings.cache_clear()
get_settings().ensure_dirs()


@pytest.fixture(scope="session", autouse=True)
def _schema() -> Generator[None]:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


@pytest.fixture()
def db() -> Generator[Session]:
    """Fresh rollback-wrapped session per test."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
