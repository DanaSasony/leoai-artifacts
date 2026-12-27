import json
import sqlite3
from pathlib import Path
from typing import BinaryIO

from ..db import db
from ..storage import StoredFile, stored_upload
from . import locks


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
    with stored_upload(storage_dir, source) as stored:
        with db(db_path) as connection:
            item_id = connection.execute(
                """INSERT INTO items (name, type, revisionable, metadata, created_by)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, type, revisionable, json.dumps(metadata), user_id),
            ).lastrowid
            insert_version(connection, item_id, 1, user_id, stored, filename,
                           prompt, parameters_json, comment)
            locks.record_event(connection, item_id, user_id, "create")
    return {"id": item_id, "version": 1}


def list_items(
    db_path: Path, limit: int, offset: int, q: str, category: str,
    created_by: int | None, locked_by: int | None, metadata: dict[str, str],
) -> list[dict]:
    conditions = []
    params: list[str | int] = []
    matches = "'[]'"
    if q:
        # Treat LIKE wildcards in filenames and engineering values literally.
        term = q.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        matches = """(
            SELECT json_group_array(v.number) FROM versions v
            WHERE v.item_id = i.id AND (
                v.filename LIKE ?1 ESCAPE '!' OR v.prompt LIKE ?1 ESCAPE '!'
                OR v.comment LIKE ?1 ESCAPE '!' OR v.parameters LIKE ?1 ESCAPE '!'
                OR EXISTS (SELECT 1 FROM json_tree(v.parameters) WHERE atom LIKE ?1 ESCAPE '!')
            )
        )"""
        conditions.append("""(
            i.name LIKE ?1 ESCAPE '!'
            OR EXISTS (SELECT 1 FROM json_each(i.metadata)
                       WHERE key LIKE ?1 ESCAPE '!' OR value LIKE ?1 ESCAPE '!')
            OR i.matching_versions <> '[]'
        )""")
        params.append(f"%{term}%")
    if category:
        conditions.append("i.type = ?")
        params.append(category)
    if created_by is not None:
        conditions.append("i.created_by = ?")
        params.append(created_by)
    if locked_by is not None:
        conditions.append("i.locked_by = ?")
        params.append(locked_by)
    for key, value in metadata.items():
        conditions.append("EXISTS (SELECT 1 FROM json_each(i.metadata) WHERE key = ? AND value = ?)")
        params.extend([key, value])

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    with db(db_path) as connection:
        rows = connection.execute(
            f"""WITH candidates AS (
                    SELECT i.*, {matches} AS matching_versions FROM items i
                )
                SELECT i.*,
                       (SELECT MAX(number) FROM versions WHERE item_id = i.id) AS latest_version
                FROM candidates i {where}
                ORDER BY (SELECT MAX(id) FROM events WHERE item_id = i.id) DESC, i.id DESC
                LIMIT ? OFFSET ?""",
            [*params, limit, offset],
        )
        return [item_dict(row) for row in rows]


def item_dict(row: sqlite3.Row) -> dict:
    item = dict(row)
    item["matching_versions"] = sorted(json.loads(item["matching_versions"]), reverse=True)
    item["metadata"] = json.loads(item["metadata"])
    item["revisionable"] = bool(item["revisionable"])
    return item


def get_file(db_path: Path, item_id: int, number: int) -> tuple[str, str] | None:
    with db(db_path) as connection:
        row = connection.execute(
            "SELECT storage_path, filename FROM versions WHERE item_id = ? AND number = ?",
            (item_id, number),
        ).fetchone()
        return None if row is None else (row["storage_path"], row["filename"])


def insert_version(
    connection: sqlite3.Connection, item_id: int, number: int, user_id: int,
    stored: StoredFile, filename: str, prompt: str | None,
    parameters_json: str | None, comment: str,
) -> None:
    connection.execute(
        """INSERT INTO versions
           (item_id, number, filename, size, sha256, storage_path,
            prompt, parameters, comment, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (item_id, number, filename, stored.size, stored.sha256, stored.storage_path,
         prompt, parameters_json, comment, user_id),
    )


def checkin(
    db_path: Path, storage_dir: Path, item_id: int, user_id: int,
    source: BinaryIO, filename: str, prompt: str | None,
    parameters_json: str | None, comment: str, keep_lock: bool,
) -> dict:
    with stored_upload(storage_dir, source) as stored:
        with db(db_path) as connection:
            # Serialize ownership checks and version allocation after streaming.
            connection.execute("BEGIN IMMEDIATE")
            locks.require_holder(connection, item_id, user_id)
            number = connection.execute(
                "SELECT MAX(number) + 1 FROM versions WHERE item_id = ?", (item_id,)
            ).fetchone()[0]
            insert_version(connection, item_id, number, user_id, stored, filename,
                           prompt, parameters_json, comment)
            if not keep_lock:
                connection.execute(
                    "UPDATE items SET locked_by = NULL, locked_at = NULL WHERE id = ?",
                    (item_id,),
                )
            locks.record_event(connection, item_id, user_id, "checkin")
    return {"id": item_id, "version": number}


def details_json(db_path: Path, item_id: int) -> str:
    # One snapshot for lock and versions. SQLite embeds the original JSON
    # numbers without converting engineering parameters to Python floats.
    with db(db_path) as connection:
        row = connection.execute(
            """SELECT json_object(
                   'id', i.id, 'name', i.name, 'type', i.type,
                   'revisionable', json(CASE i.revisionable WHEN 1 THEN 'true' ELSE 'false' END),
                   'metadata', json(i.metadata), 'locked_by', i.locked_by,
                   'locked_at', i.locked_at, 'created_by', i.created_by,
                   'created_at', i.created_at,
                   'versions', (
                       SELECT json_group_array(json_object(
                           'id', id, 'item_id', item_id, 'number', number,
                           'revision', revision, 'filename', filename, 'size', size,
                           'sha256', sha256, 'prompt', prompt, 'parameters', json(parameters),
                           'parameters_json', parameters, 'comment', comment, 'created_by', created_by, 'created_at', created_at
                       ))
                       FROM (SELECT * FROM versions WHERE item_id = i.id ORDER BY number DESC)
                   )
               ) FROM items AS i WHERE i.id = ?""",
            (item_id,),
        ).fetchone()
        if row is None:
            raise locks.ItemNotFound()
        return row[0]


def history(db_path: Path, item_id: int) -> list[dict]:
    with db(db_path) as connection:
        if not connection.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone():
            raise locks.ItemNotFound()
        rows = connection.execute(
            "SELECT * FROM events WHERE item_id = ? ORDER BY id", (item_id,)
        )
        return [dict(row) for row in rows]


def edit(db_path: Path, item_id: int, user_id: int, name: str | None,
         metadata: dict[str, str] | None) -> dict:
    with db(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        locks.require_holder(connection, item_id, user_id)
        connection.execute(
            """UPDATE items SET name = COALESCE(?, name),
               metadata = COALESCE(?, metadata) WHERE id = ?""",
            (name, json.dumps(metadata) if metadata is not None else None, item_id),
        )
        locks.record_event(connection, item_id, user_id, "edit")
    return {"id": item_id}


class ReleaseConflict(Exception):
    def __init__(self, message: str, locked_by: int | None) -> None:
        super().__init__(message)
        self.locked_by = locked_by


def revision_label(number: int) -> str:
    """One-based labels A through Z, then AA, AB and so on."""
    label = ""
    while number:
        number, digit = divmod(number - 1, 26)
        label = chr(ord("A") + digit) + label
    return label


def release(db_path: Path, item_id: int, number: int, user_id: int) -> dict:
    with db(db_path) as connection:
        # Serialize label allocation with lock changes and other releases.
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """SELECT i.locked_by, i.revisionable, v.revision
               FROM items i JOIN versions v ON v.item_id = i.id
               WHERE i.id = ? AND v.number = ?""", (item_id, number),
        ).fetchone()
        if row is None:
            raise locks.ItemNotFound()
        if row["locked_by"] not in (None, user_id):
            raise locks.NotAllowed()
        if not row["revisionable"]:
            raise ReleaseConflict("This item is not revisionable", row["locked_by"])
        if row["revision"] is not None:
            raise ReleaseConflict("This version has already been released", row["locked_by"])
        count = connection.execute(
            "SELECT COUNT(revision) FROM versions WHERE item_id = ?", (item_id,)
        ).fetchone()[0]
        revision = revision_label(count + 1)
        connection.execute(
            "UPDATE versions SET revision = ? WHERE item_id = ? AND number = ?",
            (revision, item_id, number),
        )
        locks.record_event(connection, item_id, user_id, "release")
    return {"id": item_id, "version": number, "revision": revision}
