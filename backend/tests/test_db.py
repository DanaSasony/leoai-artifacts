import asyncio
import sqlite3
from pathlib import Path

import pytest

from app.db import db, initialize
from app.main import create_app


def test_startup_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "artifacts.db"
    storage_dir = tmp_path / "storage"

    async def startup() -> None:
        app = create_app(db_path, storage_dir)
        async with app.router.lifespan_context(app):
            assert storage_dir.is_dir()
            assert db_path.is_file()
            with db(db_path) as conn:
                assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
                tables = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
                assert {"users", "items", "versions", "events"} <= {
                    row[0] for row in tables
                }
                users = conn.execute("SELECT id, name, role FROM users ORDER BY id")
                assert [tuple(row) for row in users] == [
                    (1, "Alice", "engineer"),
                    (2, "Bob", "engineer"),
                    (3, "Morgan", "admin"),
                ]

    asyncio.run(startup())
    asyncio.run(startup())


def test_version_numbers_and_revisions_are_unique_per_item(tmp_path: Path) -> None:
    path = tmp_path / "items.db"
    initialize(path)
    with db(path) as conn:
        conn.executemany(
            "INSERT INTO items (id, name, type, revisionable, created_by) "
            "VALUES (?, ?, 'drawing', 1, 1)",
            [(1, "Bracket"), (2, "Plate")],
        )
        insert = (
            "INSERT INTO versions (item_id, number, revision, storage_path, "
            "filename, size, sha256, created_by) VALUES (?, ?, ?, ?, 'part', 1, 'hash', 1)"
        )
        conn.execute(insert, (1, 1, "A", "first"))
        conn.execute(insert, (2, 1, "A", "second"))
        conn.execute(insert, (1, 2, None, "third"))
        conn.execute(insert, (1, 3, None, "fourth"))
        with pytest.raises(sqlite3.IntegrityError, match="versions.number"):
            conn.execute(insert, (1, 1, None, "duplicate-number"))
        with pytest.raises(sqlite3.IntegrityError, match="versions.revision"):
            conn.execute(insert, (1, 4, "A", "duplicate-revision"))
