"""S-4: demo tokens come from settings/env and production refuses (or warns
on) demo credentials."""

from __future__ import annotations

import pytest

from app.core.config import ProductionConfigError, Settings
from app.security import Role, get_user_from_token, user_can
from app.security import rbac as rbac_mod

_ROTATED = "rot-insp-1,rot-sup-2,rot-aud-3,rot-kb-4,rot-admin-5"


def _settings_with(tokens: str, app_env: str = "dev") -> Settings:
    return Settings(
        app_env=app_env,
        demo_tokens=tokens,
        database_url="sqlite:///./data/test_s4.db",
    )


class TestDemoTokenRotation:
    def test_default_tokens_resolve_all_roles(self):
        assert get_user_from_token("admin-token-1").role == Role.ADMIN
        assert get_user_from_token("inspector-token-1").role == Role.INSPECTOR
        assert get_user_from_token("kbadmin-token-1").role == Role.KB_ADMIN
        assert get_user_from_token("bogus") is None

    def test_rotated_tokens_accepted_old_tokens_rejected(self, monkeypatch):
        fake = _settings_with(_ROTATED)
        monkeypatch.setattr(rbac_mod, "get_settings", lambda: fake)
        monkeypatch.setattr(rbac_mod, "DEMO_USERS", rbac_mod._build_demo_users())

        # rotated token works and keeps the same role/permissions
        admin = rbac_mod.DEMO_USERS["rot-admin-5"]
        assert admin.role == Role.ADMIN
        assert user_can(admin, "documents.upload")
        # committed defaults no longer authenticate
        assert rbac_mod.DEMO_USERS.get("admin-token-1") is None

    def test_wrong_token_count_is_a_hard_config_error(self, monkeypatch):
        fake = _settings_with("only-one-token")
        monkeypatch.setattr(rbac_mod, "get_settings", lambda: fake)
        with pytest.raises(RuntimeError, match="DEMO_TOKENS must contain exactly 5"):
            rbac_mod._build_demo_users()


class TestProductionDemoGuard:
    def test_production_with_default_tokens_refused(self):
        s = Settings(
            app_env="production",
            cors_origins="https://labour.example.gov.in",
            database_url="sqlite:///./data/test_s4p.db",
        )
        with pytest.raises(ProductionConfigError, match="DEMO_TOKENS"):
            s.validate_production()

    def test_production_with_rotated_tokens_warns_but_boots(self):
        s = Settings(
            app_env="production",
            cors_origins="https://labour.example.gov.in",
            demo_tokens=_ROTATED,
            database_url="sqlite:///./data/test_s4p.db",
        )
        warnings = s.validate_production()  # must not raise
        assert any("SSO" in w for w in warnings)

    def test_dev_never_warns_about_demo_tokens(self):
        s = _settings_with(_ROTATED)
        assert s.validate_production() == []
