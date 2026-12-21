import sqlite3
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID

import pytest

from app.storage import stored_upload


@pytest.mark.parametrize("content", [b"", bytes(range(256)) * 8193], ids=["empty", "large"])
def test_stored_upload(tmp_path: Path, content: bytes) -> None:
    with stored_upload(tmp_path, BytesIO(content)) as stored:
        assert UUID(stored.storage_path).version == 4
        assert stored.size == len(content)
        assert stored.sha256 == sha256(content).hexdigest()
        path = tmp_path / stored.storage_path
        assert path.read_bytes() == content
    assert list(tmp_path.iterdir()) == [path]


def test_read_failure_removes_partial_file(tmp_path: Path) -> None:
    class BrokenStream(BytesIO):
        def read(self, size: int = -1) -> bytes:
            assert size > 0
            if self.tell():
                raise OSError("read failed")
            return super().read(size)

    with pytest.raises(OSError, match="read failed"):
        with stored_upload(tmp_path, BrokenStream(b"partial")):
            pytest.fail("Incomplete upload was published")
    assert not list(tmp_path.iterdir())


def test_move_failure_removes_temp_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_move(path: Path, destination: Path) -> Path:
        raise OSError("move failed")

    monkeypatch.setattr(Path, "replace", fail_move)
    with pytest.raises(OSError, match="move failed"):
        with stored_upload(tmp_path, BytesIO(b"data")):
            pytest.fail("Failed move was ignored")
    assert not list(tmp_path.iterdir())


def test_commit_failure_removes_only_new_file(tmp_path: Path) -> None:
    with stored_upload(tmp_path, BytesIO(b"original")) as original:
        pass
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("CREATE TABLE items (id INTEGER PRIMARY KEY)")
        db.execute("CREATE TABLE versions (item_id INTEGER REFERENCES items(id) "
                   "DEFERRABLE INITIALLY DEFERRED)")
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            with stored_upload(tmp_path, BytesIO(b"new")) as new, db:
                db.execute("INSERT INTO versions VALUES (?)", (1,))
                assert (tmp_path / new.storage_path).exists()
        assert db.execute("SELECT * FROM versions").fetchall() == []
    path = tmp_path / original.storage_path
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == b"original"


def test_filename_collision_preserves_existing_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.storage.uuid4", lambda: UUID(int=1))
    with stored_upload(tmp_path, BytesIO(b"original")) as first:
        pass
    with pytest.raises(FileExistsError):
        with stored_upload(tmp_path, BytesIO(b"replacement")):
            pytest.fail("Existing file was replaced")
    path = tmp_path / first.storage_path
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == b"original"
