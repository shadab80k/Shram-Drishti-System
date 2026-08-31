"""Unit tests: masking, RBAC, guard, mock providers, RNG determinism."""

from __future__ import annotations

import pytest

from app.core.errors import AppError
from app.core.masking import mask_fields, mask_text
from app.core.providers import registry
from app.core.providers.mock import (
    DeterministicRandom,
    MockClassifierProvider,
    MockLLMProvider,
)
from app.security.rbac import Role, User, get_user_from_token, require_permission, user_can


def test_mask_aadhaar_style_ids():
    masked = mask_text("Worker UAN 101234567890 present")
    assert "101234567890" not in masked
    assert "1" in masked and "0" in masked


def test_mask_pan_and_phone():
    text = "PAN ABCDE1234F phone 9876543210"
    masked = mask_text(text)
    assert "ABCDE1234F" not in masked
    assert "9876543210" not in masked


def test_mask_fields_keys():
    payload = {"name": "Amit", "bank_account": "123456789012", "city": "Indore"}
    out = mask_fields(payload)
    assert out["bank_account"] == "***MASKED***"
    assert out["name"] == "Amit"


def test_rbac_tokens_resolve():
    user = get_user_from_token("inspector-token-1")
    assert user is not None and user.role == Role.INSPECTOR
    assert get_user_from_token("wrong-token") is None


def test_rbac_permission_matrix():
    inspector = User(username="i", full_name="I", role=Role.INSPECTOR)
    assert user_can(inspector, "findings.read")
    assert not user_can(inspector, "audit.read")
    auditor = User(username="a", full_name="A", role=Role.AUDITOR)
    assert user_can(auditor, "audit.read")
    assert not user_can(auditor, "findings.update_status")


def test_require_permission_dependency():
    dep = require_permission("audit.read")
    inspector = User(username="i", full_name="I", role=Role.INSPECTOR)
    with pytest.raises(AppError) as exc:
        dep(inspector)
    assert exc.value.status_code == 403


def test_external_ai_guard_blocks():
    # default settings have external disabled: guard must refuse external modes
    try:
        registry._guard("external")  # noqa: SLF001
    except registry.ExternalAIEnabledError:
        pass
    else:
        msg = "guard must raise for external mode when EXTERNAL_AI_ENABLED=false"
        raise AssertionError(msg)


def test_validate_ai_safety_report():
    report = registry.validate_ai_safety()
    assert report["external_possible"] is False


def test_mock_llm_ungrounded():
    resp = MockLLMProvider().complete("anything", context=None)
    assert resp.text == "Insufficient verified evidence."
    assert resp.grounded is False


def test_mock_llm_grounded_never_invents():
    resp = MockLLMProvider().complete("q", context=["approved text"])
    assert resp.grounded is True
    assert "approved text" in resp.text


def test_classifier_registers():
    clf = MockClassifierProvider()
    wage_text = "WAGE REGISTER\nGROSS DEDUCTIONS NET PAY"
    result = clf.classify(wage_text)
    assert result.doc_type == "wage_register"
    assert result.confidence > 0.5


def test_classifier_unknown():
    result = MockClassifierProvider().classify("random gibberish text")
    assert result.doc_type == "unknown"


def test_rng_deterministic():
    a = DeterministicRandom(42)
    b = DeterministicRandom(42)
    assert [a.randint(0, 999) for _ in range(10)] == [b.randint(0, 999) for _ in range(10)]
