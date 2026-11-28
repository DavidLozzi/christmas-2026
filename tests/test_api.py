import json

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def client():
    s = Settings(mock=True, speakers=["1V6 Light Show hub", "BCG JBL Flip 5"],
                 christmas_playlist="spotify:playlist:x", alexa_verify=False)
    with TestClient(create_app(s)) as c:
        yield c


def test_index_and_state(client):
    assert "Christmas Control" in client.get("/").text
    st = client.get("/api/state").json()
    assert st["mock"] is True
    assert [s["name"] for s in st["speakers"]] == ["1V6 Light Show hub", "BCG JBL Flip 5"]
    assert st["combined"] is False


def test_connect_all_routes_audio(client):
    r = client.post("/api/speakers/connect-all").json()
    assert r["ok"] and r["state"]["combined"] is True
    assert all(s["connected"] for s in r["state"]["speakers"])


def test_volume_validation(client):
    assert client.post("/api/volume", json={"percent": 55}).json()["state"]["volume"] == 55
    assert client.post("/api/volume", json={"percent": 500}).status_code == 422


def test_speaker_volume_requires_connection(client):
    mac = client.get("/api/state").json()["speakers"][0]["mac"]
    assert client.post(f"/api/speakers/{mac}/volume", json={"percent": 30}).status_code == 400
    client.post("/api/speakers/connect", json={"mac": mac})
    assert client.post(f"/api/speakers/{mac}/volume", json={"percent": 30}).status_code == 200


def test_show_start_and_spotify_controls(client):
    st = client.post("/api/show/start").json()["state"]
    assert st["spotify"]["is_playing"]
    st = client.post("/api/spotify/pause").json()["state"]
    assert not st["spotify"]["is_playing"]


def test_alexa_endpoint(client):
    r = client.post("/all_is_bright", content=json.dumps({"request": {"type": "SessionEndedRequest"}}))
    assert r.json()["response"]["outputSpeech"]["text"] == "Goodbye"


def test_alexa_rejects_unsigned_when_verifying():
    s = Settings(mock=True, speakers=[], alexa_verify=True)
    with TestClient(create_app(s)) as c:
        r = c.post("/all_is_bright", content=json.dumps({"request": {"type": "LaunchRequest"}}))
        assert r.status_code == 400


def test_shuffle_toggle(client):
    st = client.post("/api/spotify/shuffle", json={"enabled": False}).json()["state"]
    assert st["spotify"]["shuffle"] is False
    st = client.post("/api/spotify/shuffle", json={"enabled": True}).json()["state"]
    assert st["spotify"]["shuffle"] is True
