from __future__ import annotations

import hmac
import logging

from app.config import Settings, get_settings
from app.core.errors import AppError
from app.modules.auth.passwords import hash_password, verify_password
from app.modules.auth.rate_limit import clear_failures, record_failure, too_many_failures
from app.modules.auth.sessions import issue_session, read_session

logger = logging.getLogger(__name__)

_runtime_password_hash: str | None = None


def reset_runtime_password_hash() -> None:
    global _runtime_password_hash
    _runtime_password_hash = None


def configured_password_hash(settings: Settings | None = None) -> str | None:
    global _runtime_password_hash
    current = settings or get_settings()
    if current.auth_password_hash:
        return current.auth_password_hash
    if current.auth_password:
        if _runtime_password_hash is None:
            _runtime_password_hash = hash_password(current.auth_password)
        return _runtime_password_hash
    return None


def validate_auth_configuration(settings: Settings | None = None) -> None:
    current = settings or get_settings()
    if current.app_env != "production" and not current.auth_enabled:
        return
    if current.app_env == "production" and not current.auth_enabled:
        raise RuntimeError("Authentication must be enabled in production.")
    if not current.auth_enabled:
        return
    if not current.auth_username:
        raise RuntimeError("AUTH_USERNAME is required when authentication is enabled.")
    if configured_password_hash(current) is None:
        raise RuntimeError(
            "AUTH_PASSWORD_HASH or AUTH_PASSWORD is required when authentication is enabled."
        )
    if len(current.auth_session_secret) < 32 or current.auth_session_secret in {
        "dev-only-change-me",
        "change-me",
    }:
        raise RuntimeError("AUTH_SESSION_SECRET must be a unique secret of at least 32 characters.")
    if current.app_env == "production":
        if "change-me" in current.database_url:
            raise RuntimeError("Production DATABASE_URL must not use the placeholder password.")


def authenticate(
    username: str, password: str, client_key: str, settings: Settings | None = None
) -> str:
    current = settings or get_settings()
    if too_many_failures(client_key):
        logger.warning("Sign-in blocked after repeated failures")
        raise AppError(429, "AUTH_RATE_LIMITED", "Too many sign-in attempts. Try again later.")
    stored = configured_password_hash(current)
    username_ok = hmac.compare_digest(username, current.auth_username)
    password_ok = bool(stored) and verify_password(password, stored or "")
    if not username_ok or not password_ok:
        record_failure(client_key)
        logger.info("Sign-in failed")
        raise AppError(401, "AUTH_INVALID_CREDENTIALS", "Invalid username or password.")
    clear_failures(client_key)
    logger.info("Sign-in succeeded")
    return issue_session(current.auth_username, current)


def session_username(token: str | None, settings: Settings | None = None) -> str | None:
    current = settings or get_settings()
    body = read_session(token, current)
    if body is None:
        return None
    return str(body["sub"])
