import json
from pathlib import Path
from typing import BinaryIO

from ..db import db
from ..storage import stored_upload


def user_exists(db_path: Path, user_id: int) -> bool:
    with db(db_path) as connection:
        row = connection.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone()
        return row is not None


def create_item(
    db_path: Path,
    storage_dir: Path,
    user_id: int,
    source: BinaryIO,
    filename: str,
    name: str,
    type: str,
    revisionable: bool,
    metadata: dict[str, str],
    prompt: str | None,
    parameters_json: str | None,
    comment: str,
) -> dict:
    with stored_upload(storage_dir, source) as f:
        with db(db_path) as connection:
            item_id = connection.execute(
                """INSERT INTO items (name, type, revisionable, metadata, created_by)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, type, revisionable, json.dumps(metadata), user_id),
            ).lastrowid
            connection.execute(
                """INSERT INTO versions
                   (item_id, number, filename, size, sha256, storage_path,
                    prompt, parameters, comment, created_by)
                   VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (item_id, filename, f.size, f.sha256, f.storage_path,
                 prompt, parameters_json, comment, user_id),
            )
            connection.execute(
                "INSERT INTO events (item_id, user_id, action) VALUES (?, ?, 'create')",
                (item_id, user_id),
            )
    return {"id": item_id, "version": 1}


def list_items(db_path: Path, limit: int, offset: int) -> list[dict]:
    with db(db_path) as connection:
        rows = connection.execute(
            """SELECT items.*,
                      (SELECT MAX(number) FROM versions WHERE item_id = items.id)
                          AS latest_version
               FROM items
               ORDER BY created_at DESC, id DESC
               LIMIT ? OFFSET ?""",
            (limit, offset),
        )
        items = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item["metadata"])
            item["revisionable"] = bool(item["revisionable"])
            items.append(item)
        return items


def get_file(db_path: Path, item_id: int, number: int) -> tuple[str, str] | None:
    with db(db_path) as connection:
        row = connection.execute(
            "SELECT storage_path, filename FROM versions WHERE item_id = ? AND number = ?",
            (item_id, number),
        ).fetchone()
        return None if row is None else (row["storage_path"], row["filename"])
