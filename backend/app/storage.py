from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO
from uuid import uuid4


@dataclass(frozen=True)
class StoredFile:
    storage_path: str
    size: int
    sha256: str


@contextmanager
def stored_upload(storage_dir: Path, source: BinaryIO) -> Iterator[StoredFile]:
    """Keep the upload on success. Commit the database inside this context."""
    destination = storage_dir / str(uuid4())
    digest = sha256()
    size = 0
    temporary = NamedTemporaryFile(dir=storage_dir, delete=False)
    path = Path(temporary.name)
    try:
        with temporary:
            while chunk := source.read(1024 * 1024):
                temporary.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        # Reserve the name exclusively before replacing it with the completed file.
        destination.touch(exist_ok=False)
        try:
            path.replace(destination)
            yield StoredFile(destination.name, size, digest.hexdigest())
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
    finally:
        path.unlink(missing_ok=True)
