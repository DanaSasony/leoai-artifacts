import json
from urllib.parse import urlencode

from test_items import port, request, upload
from test_workflow import CHECKOUT, VERSIONS, read


def search(port: int, **params: str | int) -> list[int]:
    return [item["id"] for item in read(port, "/items?" + urlencode(params))]


def test_partial_search_includes_old_versions_and_metadata_values(port: int) -> None:
    first = upload(metadata='{"supplier":"Titanium"}', prompt="Optimize airflow",
                   parameters='{"finish":"anodized"}', comment="Prototype")
    first = first.replace(b'filename="part.step"', b'filename="housing.step"')
    assert request(port, "/items", body=first)[0] == 201
    assert request(port, CHECKOUT, method="POST")[0] == 200
    assert request(port, VERSIONS, body=upload(minimal=True))[0] == 201
    assert request(port, "/items", body=upload(name="Bolt"))[0] == 201

    for fragment in ("rack", "itan", "ousin", "irfl", "nodiz", "ototy"):
        assert search(port, q=fragment) == [1], fragment
    result, = read(port, "/items?q=airflow")
    assert result["latest_version"] == 2
    assert result["matching_versions"] == [1]
    assert read(port, "/items?q=Titanium")[0]["matching_versions"] == []
    assert search(port, q="supplier") == [1]
    assert search(port, q="unknown_key") == []
    assert search(port, q=".ste") == [2, 1]


def test_like_wildcards_are_literal(port: int) -> None:
    for name in ("50% load", "pin_joint", "500 load pin joint"):
        assert request(port, "/items", body=upload(name=name))[0] == 201
    assert search(port, q="%") == [1]
    assert search(port, q="_") == [2]


def test_combined_filters_require_every_exact_match(port: int) -> None:
    rows = [
        ("CAD", "1", "2", "A", "Large"),
        ("CAD drawing", "1", "2", "A", "Large"),
        ("CAD", "2", "2", "A", "Large"),
        ("CAD", "1", "1", "A", "Large"),
        ("CAD", "1", "2", "AB", "Large"),
        ("CAD", "1", "2", "A", "Larger"),
    ]
    for kind, creator, holder, project, size in rows:
        metadata = json.dumps({"project": project, "size": size})
        body = upload(type=kind, metadata=metadata)
        status, data = request(port, "/items", user=creator, body=body)
        assert status == 201
        path = f"/items/{json.loads(data)['id']}/checkout"
        assert request(port, path, user=holder, method="POST")[0] == 200

    filters = {"type": "CAD", "created_by": 1, "locked_by": 2,
               "meta.project": "A", "meta.size": "Large"}
    assert search(port, q="rack", **filters) == [1]
    assert search(port, q="missing", **filters) == []


def test_paginate_matches_by_latest_activity(port: int) -> None:
    for name in ("Plate A", "Plate B", "Bolt", "Plate C"):
        assert request(port, "/items", body=upload(name=name))[0] == 201
    assert request(port, CHECKOUT, method="POST")[0] == 200
    assert search(port, q="Plate", limit=2, offset=0) == [1, 4]
    assert search(port, q="Plate", limit=2, offset=2) == [2]


def test_mixed_case_metadata_search(port: int) -> None:
    for size in ("Small", "Medium", "Large"):
        body = upload(metadata=json.dumps({"Size": size}))
        assert request(port, "/items", body=body)[0] == 201
    assert search(port, q="MEdium") == [2]
    assert search(port, q="SiZ") == [3, 2, 1]
    assert search(port, q="size", **{"meta.Size": "Medium"}) == [2]
