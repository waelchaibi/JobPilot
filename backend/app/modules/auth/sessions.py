from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from app.config import Settings


def _b64encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _b64decode(payload: str) -> bytes:
    padding = "=" * (-len(payload) % 4)
    return base64.urlsafe_b64decode(payload + padding)


def issue_session(username: str, settings: Settings, *, now: int | None = None) -> str:
    issued_at = int(now if now is not None else time.time())
    body = {
        "sub": username,
        "iat": issued_at,
        "exp": issued_at + settings.auth_session_hours * 3600,
    }
    encoded = _b64encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(
        settings.auth_session_secret.encode("utf-8"),
        encoded.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{encoded}.{signature}"


def read_session(
    token: str | None, settings: Settings, *, now: int | None = None
) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    encoded, signature = token.rsplit(".", 1)
    expected = hmac.new(
        settings.auth_session_secret.encode("utf-8"),
        encoded.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        body = json.loads(_b64decode(encoded).decode("utf-8"))
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(body, dict):
        return None
    username = body.get("sub")
    expires_at = body.get("exp")
    if not isinstance(username, str) or not isinstance(expires_at, int):
        return None
    current = int(now if now is not None else time.time())
    if expires_at < current:
        return None
    if username != settings.auth_username:
        return None
    return body
