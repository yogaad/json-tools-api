"""Tests for json-tools-api. Run: pip install pytest httpx && pytest."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from app import app

client = TestClient(app)

SAMPLE = {"name": "Yoga", "tags": ["a", "b"], "address": {"city": "Bandung", "zip": "40115"}}


def test_root_and_health():
    assert client.get("/").json()["service"] == "json-tools-api"
    assert client.get("/health").json()["status"] == "ok"


def test_validate():
    assert client.post("/validate", json={"text": '{"a": 1}'}).json() == {"valid": True, "error": None}
    bad = client.post("/validate", json={"text": "{bad"}).json()
    assert bad["valid"] is False and "line 1" in bad["error"]


def test_format_and_minify_byte_exact():
    value = {"b": 1, "a": [1, 2]}
    fmt = client.post("/format", json={"value": value, "indent": 2}).json()
    assert fmt["result"] == '{\n  "b": 1,\n  "a": [\n    1,\n    2\n  ]\n}'
    mini = client.post("/minify", json={"value": value}).json()
    assert mini["result"] == '{"b":1,"a":[1,2]}'


def test_to_typescript():
    body = client.post("/to-typescript", json={"name": "User", "value": SAMPLE}).json()
    assert "export interface UserAddress" in body["result"]
    assert "address: UserAddress;" in body["result"]
    assert "tags: string[];" in body["result"]


def test_to_python():
    body = client.post("/to-python", json={"name": "User", "value": SAMPLE}).json()
    assert "class UserAddress:" in body["result"]
    assert "address: UserAddress" in body["result"]


def test_diff_five_changes():
    a = {"name": "a", "age": 30, "tags": ["x", "y"], "addr": {"city": "A", "zip": "1"}}
    b = {"name": "b", "age": 31, "tags": ["x", "z"], "addr": {"city": "B", "zip": "1"}, "new": True}
    body = client.post("/diff", json={"a": a, "b": b}).json()
    assert body["count"] == 5
    paths = sorted(d["path"] for d in body["differences"])
    assert paths == sorted(["name", "age", "tags[1]", "addr.city", "new"])
    same = client.post("/diff", json={"a": a, "b": a}).json()
    assert same["count"] == 0


# ---------------------------------------------------------------- new endpoints
def test_flatten():
    body = client.post("/flatten", json={"value": SAMPLE}).json()
    assert body["result"] == {
        "name": "Yoga",
        "tags[0]": "a",
        "tags[1]": "b",
        "address.city": "Bandung",
        "address.zip": "40115",
    }
    assert client.post("/flatten", json={"value": 42}).status_code == 400


def test_flatten_unflatten_roundtrip():
    flat = client.post("/flatten", json={"value": SAMPLE}).json()["result"]
    back = client.post("/unflatten", json={"value": flat}).json()
    assert back["result"] == SAMPLE
    nested = {"a": {"b": [{"c": 1}, {"c": 2}]}, "empty": {}, "n": None}
    flat2 = client.post("/flatten", json={"value": nested}).json()["result"]
    back2 = client.post("/unflatten", json={"value": flat2}).json()
    assert back2["result"] == nested


def test_paths():
    body = client.post("/paths", json={"value": SAMPLE}).json()
    assert body["paths"] == [
        "name",
        "tags", "tags[0]", "tags[1]",
        "address", "address.city", "address.zip",
    ]
    assert body["count"] == 7
    assert client.post("/paths", json={"value": "scalar"}).status_code == 400
