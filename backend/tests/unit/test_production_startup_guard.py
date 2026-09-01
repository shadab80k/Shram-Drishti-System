"""Tests for the production CORS/env startup guard (audit D-9).

`Settings.validate_production()` must refuse to boot when APP_ENV=production
carries dev-default/loopback/wildcard CORS origins, and must accept an
explicit production origin list. `create_app()` must propagate the failure.
"""

from __future__ import annotations

import pytest

from app.core.config import ProductionConfigError, Settings

_DEV_DEFAULT_CORS = (
    "http://localhost:3000,http://127.0.0.1:3000,"
    "http://localhost:3001,http://127.0.0.1:3001,"
    "http://localhost:3002,http://127.0.0.1:3002"
)


def _prod_settings(cors: str) -> Settings:
    # NOTE: constructor kwargs are FIELD names (lowercase); env-var-style
    # UPPERCASE kwargs would be dropped by extra="ignore".
    return Settings(
        app_env="production",
        cors_origins=cors,
        database_url="sqlite:///./data/test_prod_guard.db",
    )


class TestValidateProduction:
    def test_dev_env_skips_guard(self):
        # dev keeps working with the default localhost origins
        s = Settings(database_url="sqlite:///./data/test_dev_guard.db")
        s.validate_production()  # must not raise

    def test_production_with_default_origins_rejected(self):
        s = _prod_settings(_DEV_DEFAULT_CORS)
        with pytest.raises(ProductionConfigError, match="dev default"):
            s.validate_production()

    def test_production_with_wildcard_rejected(self):
        s = _prod_settings("*")
        with pytest.raises(ProductionConfigError, match="\\*"):
            s.validate_production()

    def test_production_with_empty_origins_rejected(self):
        s = _prod_settings("")
        with pytest.raises(ProductionConfigError, match="empty"):
            s.validate_production()

    def test_production_with_localhost_rejected(self):
        s = _prod_settings("http://localhost:3000")
        with pytest.raises(ProductionConfigError, match="localhost"):
            s.validate_production()

    def test_production_with_explicit_origin_accepted(self):
        # Phase 4 (S-4): production now also requires rotated demo tokens
        s = Settings(
            app_env="production",
            cors_origins="https://labour.example.gov.in",
            demo_tokens="rot-insp-1,rot-sup-2,rot-aud-3,rot-kb-4,rot-admin-5",
            database_url="sqlite:///./data/test_prod_guard.db",
        )
        s.validate_production()  # explicit origin + rotated tokens: pass

    def test_loopback_rejected_even_mixed_in(self):
        s = _prod_settings("https://labour.example.gov.in,http://127.0.0.1:3000")
        with pytest.raises(ProductionConfigError, match="loopback"):
            s.validate_production()

    def test_wildcard_reports_every_problem(self):
        s = _prod_settings("*")
        with pytest.raises(ProductionConfigError) as exc:
            s.validate_production()
        assert "CORS_ORIGINS" in str(exc.value)


class TestCreateAppStartup:
    def test_create_app_propagates_guard_failure(self, monkeypatch, tmp_path):
        """APP_ENV=production + dev-default CORS must fail app creation."""
        import app.main as main_mod

        settings = Settings(
            app_env="production",
            # cors_origins left at the dev default -> guard must trip
            database_url=f"sqlite:///{tmp_path.as_posix()}/guard.db",
            storage_path=f"{tmp_path.as_posix()}/storage",
            golden_path=f"{tmp_path.as_posix()}/golden",
            model_dir=f"{tmp_path.as_posix()}/models",
        )
        # main.py imported get_settings into its own namespace at import
        # time, so patch the binding that create_app actually calls
        monkeypatch.setattr(main_mod, "get_settings", lambda: settings)

        with pytest.raises(ProductionConfigError):
            main_mod.create_app()

    def test_dev_startup_still_works(self):
        from app.main import create_app

        app = create_app()
        assert app.title == "Shram-Drishti AI"
