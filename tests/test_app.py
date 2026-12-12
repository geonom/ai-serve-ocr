"""The plugin over HTTP (ocr_plugin/app.py) with a fake engine -- no RapidOCR, no network needed."""
import base64

import pytest
from fastapi.testclient import TestClient

from ocr_plugin import app as plugin

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 16).decode()


class FakeEngine:
    def __init__(self):
        self.calls = 0

    def __call__(self, raw: bytes):
        self.calls += 1
        if b"broken" in raw:
            raise ValueError("cannot decode image from bytes")
        return [([[0, 0], [90, 0], [90, 20], [0, 20]], f"Seite {self.calls}: Grüße", 0.99)]


@pytest.fixture
def client(monkeypatch):
    fake = FakeEngine()
    monkeypatch.setattr(plugin, "load_engine", lambda: fake)
    monkeypatch.setattr(plugin, "engine_installed", lambda: True)
    plugin.release_engine()
    yield TestClient(plugin.app), fake
    plugin.release_engine()


def test_catalog(client):
    c, _ = client
    row = c.get("/v1/catalog").json()["data"][0]
    assert row["id"] == "rapidocr" and row["available"] is True and "de" in row["languages"]


def test_pages_in_order_and_the_engine_stays_loaded_until_released(client):
    c, fake = client
    r = c.post("/v1/recognize", json={"images_base64": [PNG, PNG]})
    assert r.status_code == 200 and [p["text"] for p in r.json()["pages"]] == ["Seite 1: Grüße", "Seite 2: Grüße"]
    s = c.get("/plugin/status").json()
    assert s["workers"][0]["id"] == "rapidocr" and s["workers"][0]["device"] == "cpu" and s["busy"] is False
    assert c.post("/plugin/release", json={}).json() == {"released": ["rapidocr"]}
    assert c.get("/plugin/status").json()["workers"] == []


def test_a_bad_request_is_400_and_an_unreadable_image_says_which(client):
    c, _ = client
    assert c.post("/v1/recognize", json={"images_base64": []}).status_code == 400
    bad = base64.b64encode(b"\x89PNG\r\n\x1a\nbroken").decode()
    r = c.post("/v1/recognize", json={"images_base64": [PNG, bad]})
    assert r.status_code == 400 and "image 2" in r.json()["detail"]


def test_not_set_up_is_409(client, monkeypatch):
    c, _ = client
    monkeypatch.setattr(plugin, "engine_installed", lambda: False)
    assert c.post("/v1/recognize", json={"images_base64": [PNG]}).status_code == 409
    assert c.get("/v1/catalog").json()["data"][0]["available"] is False
