import json

from test_concurrency import actions, race
from test_items import CONTENT, FILE, port, request, upload
from test_workflow import CHECKOUT, ITEM, VERSIONS, read

RELEASE = VERSIONS + "/1/release"


def patch(port: int, changes: object, user: str = "1") -> int:
    return request(port, ITEM, user, json.dumps(changes).encode(), method="PATCH")[0]


def test_edit_replaces_only_supplied_fields(port: int) -> None:
    assert request(port, "/items", body=upload())[0] == 201
    original = read(port, ITEM)["versions"]
    assert request(port, CHECKOUT, method="POST")[0] == 200
    assert request(port, "/items", body=upload())[0] == 201
    assert [i["id"] for i in read(port, "/items")] == [2, 1]
    assert patch(port, {"name": "Mount"}) == 200
    assert [i["id"] for i in read(port, "/items")] == [1, 2]
    assert read(port, ITEM)["metadata"] == {"project": "A"}
    assert patch(port, {"metadata": {"Size": "Large"}}) == 200
    item = read(port, ITEM)
    assert item["name"] == "Mount" and item["metadata"] == {"Size": "Large"}
    assert patch(port, {"name": "Plate", "metadata": {}}) == 200
    item = read(port, ITEM)
    assert item["name"] == "Plate" and item["metadata"] == {}
    assert item["locked_by"] == 1 and item["versions"] == original
    assert request(port, FILE) == (200, CONTENT)
    assert actions(port) == ["create", "checkout", "edit", "edit", "edit"]


def test_rejected_edits_have_no_effect(port: int) -> None:
    changes = {"name": "Mount"}
    assert patch(port, changes) == 404
    assert request(port, "/items", body=upload())[0] == 201
    assert patch(port, changes) == 409
    assert request(port, CHECKOUT, method="POST")[0] == 200
    before = read(port, ITEM)
    for user in ("2", "3"):
        assert patch(port, changes, user) == 403
    for invalid in (None, {}, {"name": None}, {"name": " "}, {"name": 2},
                    {"metadata": None}, {"metadata": []}, {"type": "PDF"},
                    {"name": "Mount", "metadata": {"size": 2}}):
        assert patch(port, invalid) == 400, invalid
    assert read(port, ITEM) == before
    assert actions(port) == ["create", "checkout"]


def test_release_labels_in_release_order_only(port: int) -> None:
    assert request(port, "/items", body=upload())[0] == 201
    assert request(port, CHECKOUT, method="POST")[0] == 200
    assert request(port, VERSIONS, body=upload(content=b"new", keep_lock="true"))[0] == 201
    before = read(port, ITEM)["versions"]
    assert request(port, "/items", body=upload())[0] == 201
    for number, letter in [(2, "A"), (1, "B")]:
        path = f"{VERSIONS}/{number}/release"
        status, data = request(port, path, method="POST")
        assert status == 200
        assert json.loads(data) == {"id": 1, "version": number, "revision": letter}
        status, data = request(port, path, method="POST")
        assert status == 409
        assert json.loads(data)["detail"]["locked_by"] == 1
    item = read(port, ITEM)
    assert item["locked_by"] == 1
    assert item["versions"] == [dict(before[0], revision="A"), dict(before[1], revision="B")]
    assert request(port, FILE) == (200, CONTENT)
    assert request(port, VERSIONS + "/2/file") == (200, b"new")
    assert [i["id"] for i in read(port, "/items")] == [1, 2]
    assert actions(port) == ["create", "checkout", "checkin", "release", "release"]


def test_release_errors(port: int) -> None:
    assert request(port, RELEASE, method="POST")[0] == 404
    assert request(port, "/items", body=upload())[0] == 201
    assert request(port, VERSIONS + "/2/release", method="POST")[0] == 404
    assert request(port, CHECKOUT, method="POST")[0] == 200
    for user in ("2", "3"):
        assert request(port, RELEASE, user, method="POST")[0] == 403
    assert actions(port) == ["create", "checkout"]
    assert read(port, ITEM)["versions"][0]["revision"] is None
    assert request(port, "/items", body=upload(minimal=True))[0] == 201
    assert request(port, "/items/2/versions/1/release", method="POST")[0] == 409


def test_parallel_duplicate_release(port: int) -> None:
    assert request(port, "/items", body=upload())[0] == 201
    results = race(port, RELEASE, ("1", None), ("2", None))
    assert sorted(status for status, _ in results) == [200, 409]
    assert read(port, ITEM)["versions"][0]["revision"] == "A"
    assert actions(port) == ["create", "release"]


def test_revision_rollover() -> None:
    from app.services.items import revision_label

    assert [revision_label(n) for n in (26, 27, 28, 52, 53)] == ["Z", "AA", "AB", "AZ", "BA"]
