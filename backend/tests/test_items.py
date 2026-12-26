import hashlib
import json
import socket
import threading
import time
from collections.abc import Iterator
from http.client import HTTPConnection
from pathlib import Path

import pytest
import uvicorn

from app.db import db
from app.main import create_app

CONTENT = b"STEP\x00\xff\r\n"
FILE = "/items/1/versions/1/file"


@pytest.fixture
def port(tmp_path: Path) -> Iterator[int]:
    app = create_app(tmp_path / "items.db", tmp_path / "storage")
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    with socket.create_server(("127.0.0.1", 0)) as sock:
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(0.01)
            yield sock.getsockname()[1]
        finally:
            server.should_exit = True
            thread.join(5)


def request(port: int, path: str, user: str | None = "1",
            body: bytes | None = None, *, method: str | None = None) -> tuple[int, bytes]:
    headers = {} if user is None else {"X-User-Id": user}
    if method == "PATCH":
        headers["Content-Type"] = "application/json"
    elif body is not None:
        headers["Content-Type"] = "multipart/form-data; boundary=part"
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method or ("POST" if body is not None else "GET"), path, body, headers)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def upload(include_file: bool = True, *, minimal: bool = False,
           content: bytes = CONTENT, **changes: str) -> bytes:
    fields = dict(name="Bracket", type="CAD")
    if not minimal:
        fields.update(revisionable="true", metadata='{"project":"A"}',
                      prompt="Design", parameters='{"load":5}', comment="First")
    fields.update(changes)
    prefix = '--part\r\nContent-Disposition: form-data; name='
    body = "".join(f'{prefix}"{k}"\r\n\r\n{v}\r\n' for k, v in fields.items()).encode()
    if include_file:
        body += (prefix + '"file"; filename="part.step"\r\n'
                 'Content-Type: application/octet-stream\r\n\r\n').encode() + content + b"\r\n"
    return body + b"--part--\r\n"


def test_minimal_upload(port: int, tmp_path: Path) -> None:
    assert request(port, "/items", body=upload(minimal=True))[0] == 201
    status, data = request(port, "/items")
    assert status == 200
    item, = json.loads(data)
    assert item["metadata"] == {}
    assert item["revisionable"] is False
    with db(tmp_path / "items.db") as conn:
        version, = conn.execute("SELECT prompt, parameters, comment FROM versions")
    assert tuple(version) == (None, None, "")
    assert request(port, FILE) == (200, CONTENT)


def test_paginate_duplicate_names_with_distinct_files(port: int) -> None:
    created = []
    for content in (CONTENT, b"another design"):
        status, data = request(port, "/items", body=upload(content=content))
        assert status == 201
        created.append((json.loads(data)["id"], content))

    for offset, (item_id, content) in enumerate(reversed(created)):
        status, data = request(port, f"/items?limit=1&offset={offset}")
        assert status == 200
        item, = json.loads(data)
        assert (item["id"], item["name"]) == (item_id, "Bracket")
        assert request(port, f"/items/{item_id}/versions/1/file") == (200, content)
    status, data = request(port, "/items?limit=1&offset=2")
    assert status == 200
    assert json.loads(data) == []


def test_missing_version_of_existing_item(port: int) -> None:
    assert request(port, "/items", body=upload())[0] == 201
    assert request(port, "/items/1/versions/2/file")[0] == 404
    assert request(port, FILE) == (200, CONTENT)


def test_create_list_download(port: int, tmp_path: Path) -> None:
    status, data = request(port, "/items", body=upload())
    assert status == 201
    created = json.loads(data)
    assert (created["id"], created["version"]) == (1, 1)
    with db(tmp_path / "items.db") as conn:
        item, = conn.execute("SELECT * FROM items")
        version, = conn.execute("SELECT * FROM versions")
    assert (item["id"], item["name"], item["type"], item["revisionable"]) == (1, "Bracket", "CAD", 1)
    assert item["locked_by"] is item["locked_at"] is None
    assert json.loads(item["metadata"]) == {"project": "A"}
    assert item["created_by"] == version["created_by"] == 1
    assert (version["item_id"], version["number"], version["filename"]) == (1, 1, "part.step")
    assert (version["prompt"], version["comment"]) == ("Design", "First")
    assert json.loads(version["parameters"]) == {"load": 5}
    assert version["size"] == len(CONTENT)
    assert version["sha256"] == hashlib.sha256(CONTENT).hexdigest()
    storage = tmp_path / "storage"
    saved = (storage / version["storage_path"]).resolve()
    assert saved.is_relative_to(storage.resolve()) and "part.step" not in saved.name
    assert saved.read_bytes() == CONTENT

    status, data = request(port, "/items", user="2")
    assert status == 200
    row, = json.loads(data)
    assert (row["id"], row["latest_version"]) == (1, 1)
    assert request(port, FILE, user="2") == (200, CONTENT)
    saved.unlink()
    assert request(port, FILE)[0] == 404


@pytest.mark.parametrize("user", [None, "bad", "999"])
def test_user_required(port: int, user: str | None) -> None:
    assert request(port, "/items", user, upload())[0] == 400
    assert request(port, "/items", user)[0] == 400
    assert request(port, FILE, user)[0] == 400


@pytest.mark.parametrize("body", [
    upload(include_file=False), upload(name=""), upload(type=""),
    upload(parameters='{"load":NaN}'),
    upload(metadata='{"key":1}'), upload(parameters="{"), upload(revisionable="bad"),
])
def test_invalid_create(port: int, body: bytes) -> None:
    assert request(port, "/items", body=body)[0] == 400


def test_failed_insert_cleans_up(port: int, tmp_path: Path) -> None:
    path = tmp_path / "items.db"
    with db(path) as conn:
        conn.execute("""CREATE TRIGGER fail_version AFTER INSERT ON versions
                        BEGIN SELECT RAISE(ABORT, 'forced failure'); END""")
    assert request(port, "/items", body=upload())[0] == 500
    with db(path) as conn:
        assert conn.execute("SELECT * FROM items").fetchall() == []
        assert conn.execute("SELECT * FROM versions").fetchall() == []
    assert not any(p.is_file() for p in (tmp_path / "storage").rglob("*"))


def test_metadata_schema_and_round_trip(port: int) -> None:
    status, data = request(port, "/openapi.json", user=None)
    assert status == 200
    schema = json.loads(data)
    body = schema["paths"]["/items"]["post"]["requestBody"]
    ref = body["content"]["multipart/form-data"]["schema"]["$ref"]
    properties = schema["components"]["schemas"][ref.split("/")[-1]]["properties"]
    assert properties["prompt"]["default"] == ""
    assert properties["parameters"]["default"] == ""
    field = properties["metadata"]
    assert field["example"] == {}
    assert field["type"] == "object"
    assert field["additionalProperties"]["type"] == "string"
    metadata = {"Size": "Large", "Material": "Steel"}
    assert request(port, "/items", body=upload(metadata=json.dumps(metadata)))[0] == 201
    assert json.loads(request(port, "/items")[1])[0]["metadata"] == metadata
    assert request(port, "/items", body=upload(metadata='"Size":"Large"'))[0] == 400


@pytest.mark.parametrize("value, expected", [
    ("Large", "Large"),
    ('"Large"', "Large"),
    ('{"Size":"Large","load":500}', {"Size": "Large", "load": 500}),
    ("", None),
])
def test_parameters(port: int, tmp_path: Path, value: str, expected: object) -> None:
    assert request(port, "/items", body=upload(parameters=value))[0] == 201
    with db(tmp_path / "items.db") as conn:
        stored = conn.execute("SELECT parameters FROM versions").fetchone()[0]
    assert (json.loads(stored) if stored is not None else None) == expected


def test_parameters_preserve_precision(port: int, tmp_path: Path) -> None:
    parameters = '{"tolerance":0.1234567890123456789}'
    assert request(port, "/items", body=upload(parameters=parameters))[0] == 201
    with db(tmp_path / "items.db") as conn:
        assert conn.execute("SELECT parameters FROM versions").fetchone()[0] == parameters


def test_frontend_and_api_share_origin(port: int) -> None:
    status, html = request(port, "/", user=None)
    assert status == 200
    for asset in ("/app.js", "/style.css"):
        assert asset.encode() in html
        assert request(port, asset, user=None)[0] == 200
    assert request(port, "/items")[0] == 200
    assert request(port, "/docs", user=None)[0] == 200
