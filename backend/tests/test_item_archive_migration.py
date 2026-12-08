"""Tests for the Alembic migration adding archive fields to Item.

These run against an isolated scratch database so the shared test database
used by the other tests is never downgraded.
"""

import os
import subprocess
import sys
import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

from app.core.config import settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
REVISION_ID = "a7c3d91b5e24"
PARENT_REVISION = "fe56fa70289e"


def _script_directory() -> ScriptDirectory:
    return ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini")))


def _db_url(database: str) -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=settings.POSTGRES_USER,
        password=settings.POSTGRES_PASSWORD,
        host=settings.POSTGRES_SERVER,
        port=settings.POSTGRES_PORT,
        database=database,
    )


def _alembic(database: str, *args: str) -> None:
    env = {**os.environ, "POSTGRES_DB": database}
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def scratch_db() -> Generator[tuple[str, Engine]]:
    name = f"migration_test_{uuid.uuid4().hex[:12]}"
    admin = create_engine(_db_url(settings.POSTGRES_DB), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(
            text(f"CREATE DATABASE \"{name}\" ENCODING 'UTF8' TEMPLATE template0")
        )
    engine = create_engine(_db_url(name))
    try:
        yield name, engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _item_columns(engine: Engine) -> dict[str, tuple[str, str]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT column_name, is_nullable, data_type "
                "FROM information_schema.columns WHERE table_name = 'item'"
            )
        ).all()
    return {r[0]: (r[1], r[2]) for r in rows}


def test_migration_is_chained_from_previous_head_with_single_head() -> None:
    script = _script_directory()
    revision = script.get_revision(REVISION_ID)
    assert revision is not None
    assert revision.down_revision == PARENT_REVISION
    assert script.get_heads() == [REVISION_ID]


def test_migration_upgrade_backfills_and_downgrade_removes_columns(
    scratch_db: tuple[str, Engine],
) -> None:
    name, engine = scratch_db
    _alembic(name, "upgrade", PARENT_REVISION)
    columns = _item_columns(engine)
    assert "is_archived" not in columns
    assert "archived_at" not in columns

    # Pre-existing rows created before the migration
    user_id, item_id = uuid.uuid4(), uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                'INSERT INTO "user" (id, email, is_active, is_superuser, '
                "hashed_password) VALUES (:id, :email, true, false, 'x')"
            ),
            {"id": user_id, "email": f"{user_id}@example.com"},
        )
        conn.execute(
            text("INSERT INTO item (id, title, owner_id) VALUES (:id, 'old', :owner)"),
            {"id": item_id, "owner": user_id},
        )

    _alembic(name, "upgrade", "head")
    columns = _item_columns(engine)
    assert columns["is_archived"] == ("NO", "boolean")
    assert columns["archived_at"] == ("YES", "timestamp with time zone")
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT is_archived, archived_at FROM item WHERE id = :id"),
            {"id": item_id},
        ).one()
    assert row.is_archived is False
    assert row.archived_at is None

    _alembic(name, "downgrade", PARENT_REVISION)
    columns = _item_columns(engine)
    assert "is_archived" not in columns
    assert "archived_at" not in columns
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM item")).scalar() == 1
