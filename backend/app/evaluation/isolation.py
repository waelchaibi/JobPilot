"""Create, reset, and prove isolation of the evaluation database."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from sqlalchemy import create_engine, text

from app.evaluation import FORBIDDEN_RESET_DATABASES
from app.evaluation.db import (
    database_name,
    development_database_url,
    eval_database_url,
    reset_eval_engine,
)

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _admin_url(url: str) -> str:
    parsed = urlparse(url.replace("postgresql+psycopg", "postgresql", 1))
    admin = parsed._replace(path="/postgres")
    return urlunparse(admin).replace("postgresql://", "postgresql+psycopg://", 1)


def assert_eval_database_name(url: str | None = None) -> str:
    name = database_name(url or eval_database_url())
    if name in FORBIDDEN_RESET_DATABASES:
        raise RuntimeError(
            f"Refusing to use database '{name}' as the evaluation database. "
            "Reset may only touch the isolated evaluation database."
        )
    if name != "jobpilot_eval" and not name.endswith("_eval"):
        raise RuntimeError(
            "Evaluation database name must be jobpilot_eval or end with "
            f"_eval, got '{name}'."
        )
    return name


def ensure_eval_database() -> str:
    name = assert_eval_database_name()
    admin = create_engine(_admin_url(eval_database_url()), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
        ).scalar()
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    eval_engine = create_engine(eval_database_url(), isolation_level="AUTOCOMMIT")
    with eval_engine.connect() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    eval_engine.dispose()
    return name


def migrate_eval_database() -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = eval_database_url()
    subprocess.run(
        [os.environ.get("PYTHON", "python"), "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_ROOT),
        env=env,
        check=True,
    )


def reset_eval_database() -> dict[str, str]:
    """Drop and recreate only the evaluation database, then reapply migrations."""
    name = assert_eval_database_name()
    reset_eval_engine()
    admin = create_engine(_admin_url(eval_database_url()), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :name AND pid <> pg_backend_pid()"
            ),
            {"name": name},
        )
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    eval_engine = create_engine(eval_database_url(), isolation_level="AUTOCOMMIT")
    with eval_engine.connect() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    eval_engine.dispose()
    migrate_eval_database()
    reset_eval_engine()
    return {"database": name, "status": "reset"}


def snapshot_database(url: str) -> dict[str, int | str | None]:
    engine = create_engine(url)
    with engine.connect() as connection:
        profiles = connection.execute(text("SELECT COUNT(*) FROM candidate_profile")).scalar()
        jobs = connection.execute(text("SELECT COUNT(*) FROM jobs")).scalar()
        matches = connection.execute(text("SELECT COUNT(*) FROM job_matches")).scalar()
        marker = connection.execute(
            text("SELECT full_name FROM candidate_profile ORDER BY created_at ASC LIMIT 1")
        ).scalar()
        dbname = connection.execute(text("SELECT current_database()")).scalar()
    engine.dispose()
    return {
        "database": dbname,
        "profiles": int(profiles or 0),
        "jobs": int(jobs or 0),
        "matches": int(matches or 0),
        "first_profile_name": marker,
    }


def prove_isolation() -> dict:
    """Reset evaluation storage and show the development database is unchanged."""
    development_before = snapshot_database(development_database_url())
    eval_before = None
    try:
        eval_before = snapshot_database(eval_database_url())
    except Exception:
        eval_before = {"database": database_name(eval_database_url()), "status": "unavailable"}
    reset_eval_database()
    development_after = snapshot_database(development_database_url())
    eval_after = snapshot_database(eval_database_url())
    unchanged = development_before == development_after
    return {
        "development_before": development_before,
        "development_after": development_after,
        "development_unchanged": unchanged,
        "eval_before": eval_before,
        "eval_after": eval_after,
        "eval_database": database_name(eval_database_url()),
        "development_database": database_name(development_database_url()),
    }
