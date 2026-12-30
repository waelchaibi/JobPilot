from __future__ import annotations

from urllib.parse import urlparse

ALLOWED_HOSTS = {
    "127.0.0.1",
    "localhost",
    "::1",
    "synthetic-portal",
    "api",
}


def destination_allowed(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower().rstrip(".")
    if host not in ALLOWED_HOSTS:
        return False
    path = parsed.path or ""
    return "/synthetic-portal/" in path or path.startswith("/synthetic-portal")
