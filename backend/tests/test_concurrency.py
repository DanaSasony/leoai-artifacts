import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from app.db import db
from test_items import port, request, upload


def race(port: int, path: str, *calls: tuple[str, bytes | None]) -> list[tuple[int, bytes]]:
    start = Barrier(2, timeout=5)

    def post(call: tuple[str, bytes | None]) -> tuple[int, bytes]:
        user, body = call
        start.wait()
        return request(port, path, user, body, method="POST")

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(post, calls))


def actions(port: int) -> list[str]:
    status, data = request(port, "/items/1/history")
    assert status == 200
    return [event["action"] for event in json.loads(data)]


def test_parallel_checkout(port: int) -> None:
    assert request(port, "/items", body=upload())[0] == 201
    results = race(port, "/items/1/checkout", ("1", None), ("2", None))
    statuses = [status for status, _ in results]
    assert sorted(statuses) == [200, 409]
    winner = statuses.index(200) + 1
    assert json.loads(results[statuses.index(409)][1])["detail"]["locked_by"] == winner
    assert json.loads(request(port, "/items/1")[1])["locked_by"] == winner
    assert actions(port) == ["create", "checkout"]


def test_parallel_default_checkins(port: int, tmp_path: Path) -> None:
    assert request(port, "/items", body=upload())[0] == 201
    assert request(port, "/items/1/checkout", method="POST")[0] == 200
    contents = (b"first", b"second")
    results = race(port, "/items/1/versions", *(("1", upload(content=c)) for c in contents))
    statuses = [status for status, _ in results]
    assert sorted(statuses) == [201, 409]
    winner = statuses.index(201)
    assert json.loads(results[winner][1]) == {"id": 1, "version": 2}
    assert request(port, "/items/1/versions/2/file") == (200, contents[winner])
    item = json.loads(request(port, "/items/1")[1])
    assert item["locked_by"] is item["locked_at"] is None
    assert [v["number"] for v in item["versions"]] == [2, 1]
    assert actions(port) == ["create", "checkout", "checkin"]
    assert len(list((tmp_path / "storage").iterdir())) == 2


def test_failed_checkin_rolls_back(port: int, tmp_path: Path) -> None:
    assert request(port, "/items", body=upload())[0] == 201
    assert request(port, "/items/1/checkout", method="POST")[0] == 200
    before = json.loads(request(port, "/items/1")[1])
    assert before["locked_by"] == 1
    storage = tmp_path / "storage"
    files = {p: p.read_bytes() for p in storage.iterdir()}
    with db(tmp_path / "items.db") as conn:
        conn.execute("""CREATE TRIGGER fail_checkin AFTER INSERT ON events
                        WHEN NEW.action = 'checkin'
                        BEGIN SELECT RAISE(ABORT, 'forced failure'); END""")
    assert request(port, "/items/1/versions", body=upload(content=b"new"))[0] == 500
    assert json.loads(request(port, "/items/1")[1]) == before
    assert actions(port) == ["create", "checkout"]
    assert {p: p.read_bytes() for p in storage.iterdir()} == files
