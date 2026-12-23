import pytest

from app.config import Settings
from app.core.errors import AppError
from app.modules.auth.passwords import hash_password, verify_password
from app.modules.auth.rate_limit import reset_rate_limit, too_many_failures
from app.modules.auth.service import (
    authenticate,
    reset_runtime_password_hash,
    validate_auth_configuration,
)
from app.modules.auth.sessions import issue_session, read_session


def _settings(**overrides) -> Settings:
    values = {
        "auth_enabled": True,
        "auth_username": "owner",
        "auth_password": "correct-horse",
        "auth_password_hash": None,
        "auth_session_secret": "unit-test-session-secret-value-32",
        "auth_session_hours": 12,
        "app_env": "test",
        "database_url": "postgresql+psycopg://jobpilot:jobpilot@localhost:5432/jobpilot_test",
    }
    values.update(overrides)
    return Settings(**values)


def test_password_hash_round_trip() -> None:
    stored = hash_password("correct-horse")
    assert stored.startswith("pbkdf2_sha256:")
    assert verify_password("correct-horse", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("correct-horse", "not-a-hash")


def test_session_rejects_tampering_and_expiry() -> None:
    settings = _settings()
    token = issue_session("owner", settings, now=1_000)
    assert read_session(token, settings, now=1_000)["sub"] == "owner"
    assert read_session(token + "x", settings, now=1_000) is None
    assert read_session(token, settings, now=1_000 + 13 * 3600) is None


def test_authenticate_rejects_bad_password_without_leaking_reason() -> None:
    reset_rate_limit()
    reset_runtime_password_hash()
    settings = _settings()
    with pytest.raises(AppError) as exc:
        authenticate("owner", "wrong-password", "test-client", settings)
    assert exc.value.detail["code"] == "AUTH_INVALID_CREDENTIALS"
    token = authenticate("owner", "correct-horse", "test-client", settings)
    assert read_session(token, settings)["sub"] == "owner"


def test_authenticate_rate_limits_repeated_failures() -> None:
    reset_rate_limit()
    reset_runtime_password_hash()
    settings = _settings()
    for _ in range(5):
        with pytest.raises(AppError):
            authenticate("owner", "wrong-password", "rate-client", settings)
    assert too_many_failures("rate-client")
    with pytest.raises(AppError) as exc:
        authenticate("owner", "correct-horse", "rate-client", settings)
    assert exc.value.status_code == 429


def test_production_requires_authentication_and_strong_secret() -> None:
    with pytest.raises(RuntimeError, match="Authentication must be enabled"):
        validate_auth_configuration(_settings(app_env="production", auth_enabled=False))
    with pytest.raises(RuntimeError, match="AUTH_SESSION_SECRET"):
        validate_auth_configuration(
            _settings(app_env="production", auth_session_secret="change-me")
        )
