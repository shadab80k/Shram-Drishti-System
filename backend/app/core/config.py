"""Application settings.

Environment-based typed configuration with safe defaults: mock AI, local
SQLite and local filesystem storage. External AI can never be enabled by
accident - see `core/providers/registry.py` startup guard.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Shram-Drishti AI"
    app_env: str = "dev"
    api_prefix: str = "/api/v1"
    cors_origins: str = (
        "http://localhost:3000,http://127.0.0.1:3000,"
        "http://localhost:3001,http://127.0.0.1:3001,"
        "http://localhost:3002,http://127.0.0.1:3002"
    )

    database_url: str = "sqlite:///./data/shram_drishti.db"

    storage_mode: str = "local"
    storage_path: str = "./data/storage"
    golden_path: str = "./data/golden"
    model_dir: str = "./data/models"

    ai_mode: str = "mock"
    llm_mode: str = "mock"
    external_ai_enabled: bool = False
    ocr_mode: str = "mock"
    kb_mode: str = "local"

    rules_version: str = "rules-v1"
    risk_config_version: str = "risk-v1"
    kb_version: str = "synthetic-kb-v1"

    log_level: str = "INFO"
    log_json: bool = True

    rate_limit_per_minute: int = 600

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def ensure_dirs(self) -> None:
        for raw in (self.storage_path, self.golden_path, self.model_dir):
            Path(raw).mkdir(parents=True, exist_ok=True)
        if self.database_url.startswith("sqlite:///"):
            db_file = Path(self.database_url.removeprefix("sqlite:///"))
            db_file.parent.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
