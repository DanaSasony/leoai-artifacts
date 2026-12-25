from pathlib import Path
from sqlite3 import Connection

from ..db import db


class ItemNotFound(Exception):
    pass


class NotAllowed(Exception):
    pass


class LockConflict(Exception):
    def __init__(self, locked_by: int | None) -> None:
        super().__init__(locked_by)
        self.locked_by = locked_by


def record_event(connection: Connection, item_id: int, user_id: int, action: str) -> None:
    connection.execute(
        "INSERT INTO events (item_id, user_id, action) VALUES (?, ?, ?)",
        (item_id, user_id, action),
    )


def _lock_state(connection: Connection, item_id: int) -> dict:
    row = connection.execute(
        "SELECT id, locked_by, locked_at FROM items WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None:
        raise ItemNotFound
    return dict(row)


def require_holder(connection: Connection, item_id: int, user_id: int) -> None:
    """Call inside the transaction protecting the write."""
    holder = _lock_state(connection, item_id)["locked_by"]
    if holder is None:
        raise LockConflict(None)
    if holder != user_id:
        raise NotAllowed


def checkout(db_path: Path, item_id: int, user_id: int) -> dict:
    with db(db_path) as connection:
        updated = connection.execute(
            """UPDATE items SET locked_by = ?, locked_at = CURRENT_TIMESTAMP
               WHERE id = ? AND locked_by IS NULL""",
            (user_id, item_id),
        ).rowcount
        state = _lock_state(connection, item_id)
        if not updated:
            raise LockConflict(state["locked_by"])
        record_event(connection, item_id, user_id, "checkout")
        return state


def unlock(db_path: Path, item_id: int, user_id: int) -> dict:
    with db(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            require_holder(connection, item_id, user_id)
            action = "cancel"
        except NotAllowed:
            admin = connection.execute(
                "SELECT 1 FROM users WHERE id = ? AND role = 'admin'", (user_id,)
            ).fetchone()
            if admin is None:
                raise
            action = "force_unlock"

        connection.execute(
            "UPDATE items SET locked_by = NULL, locked_at = NULL WHERE id = ?",
            (item_id,),
        )
        record_event(connection, item_id, user_id, action)
        return {"id": item_id, "locked_by": None, "locked_at": None}
