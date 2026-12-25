import json

from test_items import port, request, upload

ITEM = "/items/1"
CHECKOUT = ITEM + "/checkout"
LOCK = ITEM + "/lock"
VERSIONS = ITEM + "/versions"


def read(port: int, path: str) -> dict | list:
    status, data = request(port, path, user="2")
    assert status == 200
    return json.loads(data)


def test_checkin_keeps_then_releases_lock(port: int) -> None:
    assert request(port, "/items", body=upload(content=b"original"))[0] == 201
    assert read(port, ITEM)["locked_by"] is None
    assert request(port, CHECKOUT, method="POST")[0] == 200
    locked = read(port, ITEM)
    assert locked["locked_by"] == 1 and locked["locked_at"]

    second = upload(content=b"updated", prompt="Resize", parameters='{"load":9}',
                    comment="Second", keep_lock="true")
    status, data = request(port, VERSIONS, body=second)
    assert status == 201 and json.loads(data) == {"id": 1, "version": 2}
    assert read(port, ITEM)["locked_by"] == 1
    third = upload(minimal=True, content=b"final")
    status, data = request(port, VERSIONS, body=third)
    assert status == 201 and json.loads(data) == {"id": 1, "version": 3}

    item = read(port, ITEM)
    assert item["locked_by"] is item["locked_at"] is None
    assert [(v["number"], v["prompt"], v["parameters"], v["comment"])
            for v in item["versions"]] == [
        (3, None, None, ""),
        (2, "Resize", {"load": 9}, "Second"),
        (1, "Design", {"load": 5}, "First"),
    ]
    for n, content in enumerate((b"original", b"updated", b"final"), 1):
        assert request(port, f"{VERSIONS}/{n}/file", user="2") == (200, content)
    assert [e["action"] for e in read(port, ITEM + "/history")] == [
        "create", "checkout", "checkin", "checkin",
    ]


def test_lock_permissions_cancel_and_force_unlock(port: int) -> None:
    assert request(port, "/items", body=upload())[0] == 201
    assert request(port, VERSIONS, body=upload())[0] == 409
    assert request(port, LOCK, method="DELETE")[0] == 409
    assert request(port, CHECKOUT, user="2", method="POST")[0] == 200
    for user in ("1", "2", "3"):
        status, data = request(port, CHECKOUT, user=user, method="POST")
        assert status == 409 and json.loads(data)["detail"]["locked_by"] == 2
    for user in ("1", "3"):
        assert request(port, VERSIONS, user=user, body=upload())[0] == 403
    assert request(port, LOCK, method="DELETE")[0] == 403
    assert read(port, ITEM)["locked_by"] == 2
    assert request(port, LOCK, user="2", method="DELETE")[0] == 200
    assert request(port, CHECKOUT, method="POST")[0] == 200
    assert request(port, LOCK, user="3", method="DELETE")[0] == 200
    item = read(port, ITEM)
    assert item["locked_by"] is item["locked_at"] is None
    assert len(item["versions"]) == 1
    assert [(e["action"], e["user_id"]) for e in read(port, ITEM + "/history")] == [
        ("create", 1), ("checkout", 2), ("cancel", 2),
        ("checkout", 1), ("force_unlock", 3),
    ]


def test_missing_item(port: int) -> None:
    assert request(port, ITEM)[0] == 404
    assert request(port, ITEM + "/history")[0] == 404
    assert request(port, CHECKOUT, method="POST")[0] == 404
    assert request(port, LOCK, method="DELETE")[0] == 404
    assert request(port, VERSIONS, body=upload())[0] == 404


def test_activity_order_and_details(port: int) -> None:
    parameters = '{"tolerance":0.1234567890123456789}'
    assert request(port, "/items", body=upload(parameters=parameters))[0] == 201
    assert request(port, "/items", body=upload())[0] == 201
    assert [i["id"] for i in read(port, "/items")] == [2, 1]
    assert request(port, CHECKOUT, method="POST")[0] == 200
    assert [i["id"] for i in read(port, "/items")] == [1, 2]
    status, body = request(port, ITEM, user="2")
    assert status == 200 and parameters.encode() in body
    item = json.loads(body)
    assert item["revisionable"] is True
    assert item["metadata"] == {"project": "A"}
    assert "storage_path" not in item["versions"][0]
    assert request(port, VERSIONS + "/1/file", user="2")[0] == 200
