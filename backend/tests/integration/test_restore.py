import os
import shutil
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import text

from app.core.db import engine


def _database_url() -> str:
    return os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")


@pytest.mark.skipif(
    shutil.which("pg_dump") is None or shutil.which("pg_restore") is None,
    reason="pg_dump is required",
)
def test_database_dump_and_restore_round_trip(tmp_path: Path) -> None:
    dump_path = tmp_path / "database.dump"
    marker = "restore-round-trip"
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE IF NOT EXISTS restore_probe (id text primary key)"))
        connection.execute(text("DELETE FROM restore_probe"))
        connection.execute(
            text("INSERT INTO restore_probe (id) VALUES (:marker)"),
            {"marker": marker},
        )

    env = os.environ.copy()
    subprocess.run(
        ["pg_dump", "--format=custom", "--no-owner", f"--file={dump_path}", _database_url()],
        check=True,
        env=env,
    )

    with engine.begin() as connection:
        connection.execute(text("UPDATE restore_probe SET id = 'mutated'"))

    restored = subprocess.run(
        [
            "pg_restore",
            "--clean",
            "--if-exists",
            "--no-owner",
            f"--dbname={_database_url()}",
            str(dump_path),
        ],
        check=False,
        env=env,
        capture_output=True,
        text=True,
    )
    if restored.returncode not in {0, 1}:
        raise AssertionError(restored.stderr or "pg_restore failed")

    with engine.begin() as connection:
        restored = connection.execute(text("SELECT id FROM restore_probe")).scalar()
        connection.execute(text("DROP TABLE restore_probe"))
    assert restored == marker
