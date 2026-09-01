"""Application settings.

Environment-based typed configuration with safe defaults: mock AI, local
SQLite and local filesystem storage. External AI can never be enabled by
accident - see `core/providers/registry.py` startup guard.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class ProductionConfigError(RuntimeError):
    """Raised at startup when production config is unsafe (audit D-9)."""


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

    # S-4: demo auth tokens are environment-rotatable so a deployment never
    # has to ship the committed demo defaults. Order (role -> token):
    # inspector, supervisor, auditor, kb_admin, admin.
    demo_tokens: str = (
        "inspector-token-1,supervisor-token-1,auditor-token-1,kbadmin-token-1,admin-token-1"
    )

    # Upload endpoint (audit B-1): max upload size in MB and allowed MIME types.
    max_upload_mb: int = 25
    upload_allowed_mimes: str = "image/png,image/jpeg,application/pdf"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def upload_allowed_mime_list(self) -> list[str]:
        return [m.strip() for m in self.upload_allowed_mimes.split(",") if m.strip()]

    def validate_production(self) -> list[str]:
        """Startup guard for APP_ENV=production (audits D-9 and S-4).

        Production must never run on the demo default CORS list or a
        wildcard; require an explicit CORS_ORIGINS so a public deployment
        cannot silently open the API to arbitrary origins. Demo auth tokens
        left at their committed defaults are refused outright; rotated
        tokens still earn a warning because demo-token auth itself must be
        replaced by SSO before real use. Returns the list of non-fatal
        warnings (empty when everything is explicit).
        """
        warnings: list[str] = []
        if self.app_env != "production":
            return warnings
        defaults = {
            "http://localhost:3000,http://127.0.0.1:3000,"
            "http://localhost:3001,http://127.0.0.1:3001,"
            "http://localhost:3002,http://127.0.0.1:3002"
        }
        origins = self.cors_origin_list
        problems: list[str] = []
        if "*" in origins:
            problems.append("CORS_ORIGINS contains '*'")
        if not origins:
            problems.append("CORS_ORIGINS is empty")
        if self.cors_origins in defaults:
            problems.append("CORS_ORIGINS still has the dev default value")
        if any(o.startswith("http://localhost") or o.startswith("http://127.") for o in origins):
            problems.append(
                "CORS_ORIGINS contains a localhost/loopback origin"
            )
        # S-4: known-public demo credentials are a hard refuse in production
        if self.demo_tokens == Settings.model_fields["demo_tokens"].default:
            problems.append(
                "DEMO_TOKENS still has the committed demo defaults"
            )
        if problems:
            msg = (
                "Production startup guard failed: "
                + "; ".join(problems)
                + ". Set APP_ENV=dev for local development, or configure an "
                "explicit production CORS_ORIGINS and rotate DEMO_TOKENS."
            )
            raise ProductionConfigError(msg)
        warnings.append(
            "Demo-token auth is active in production; replace with SSO "
            "(Parichay/OIDC adapter) before real use."
        )
        return warnings

    @property
    def demo_token_list(self) -> list[str]:
        return [t.strip() for t in self.demo_tokens.split(",") if t.strip()]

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
