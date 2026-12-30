"""Separate SQLAlchemy engine for the evaluation database."""

from __future__ import annotations

from collections.abc import Generator
from urllib.parse import urlparse

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_ENGINE: Engine | None = None
_SESSION: sessionmaker[Session] | None = None


def database_name(url: str) -> str:
    parsed = urlparse(url.replace("postgresql+psycopg", "postgresql", 1))
    return (parsed.path or "").lstrip("/")


def eval_database_url() -> str:
    return get_settings().eval_database_url


def development_database_url() -> str:
    return get_settings().database_url


def get_eval_engine() -> Engine:
    global _ENGINE, _SESSION
    url = eval_database_url()
    if _ENGINE is None or str(_ENGINE.url) != url:
        _ENGINE = create_engine(url, pool_pre_ping=True)
        _SESSION = sessionmaker(
            bind=_ENGINE, autoflush=False, autocommit=False, expire_on_commit=False
        )
    return _ENGINE


def EvalSessionLocal() -> Session:
    get_eval_engine()
    assert _SESSION is not None
    return _SESSION()


def get_eval_db() -> Generator[Session, None, None]:
    db = EvalSessionLocal()
    try:
        yield db
    finally:
        db.close()


def reset_eval_engine() -> None:
    global _ENGINE, _SESSION
    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = None
    _SESSION = None
