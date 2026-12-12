import pytest
from fastapi.testclient import TestClient

from backend import demo, main
from backend.smoke_test import Model, smoke

CHAT = "/api/v1/chat"


def test_dialog_scenarios():
    smoke()


@pytest.mark.parametrize("body", [
    {"message": " "},
    {"message": "x" * 4001},
    {"message": "SQL", "profile": {"admin": True}},
    {"message": "SQL", "demo_profile_id": "partial-data-profile"},
])
def test_invalid_request_never_reaches_model(body):
    model = Model()
    with TestClient(main.create_app(model=model, catalog=demo, demo_enabled=False)) as client:
        response = client.post(CHAT, json=body)
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_request"
        assert not model.inputs


def test_capacity_recovers_after_session_expiry(monkeypatch):
    monkeypatch.setattr(main, "SESSION_LIMIT", 1)
    model = Model()
    with TestClient(main.create_app(model=model, catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "SQL"}).json()
        assert client.post(CHAT, json={"message": "Python"}).status_code == 503
        monkeypatch.setattr(main, "SESSION_TTL", 0)
        expired = client.post(CHAT, json={"message": "SQL", "session_id": first["session_id"]})
        assert expired.status_code == 404
        assert expired.json()["error"]["code"] == "session_not_found"
        assert client.post(CHAT, json={"message": "Python"}).status_code == 200


def test_failed_first_turn_releases_session(monkeypatch):
    monkeypatch.setattr(main, "SESSION_LIMIT", 1)
    model = Model()
    model.fail = True
    with TestClient(main.create_app(model=model, catalog=demo)) as client:
        assert client.post(CHAT, json={"message": "SQL"}).status_code == 503
        model.fail = False
        assert client.post(CHAT, json={"message": "Python"}).status_code == 200
        assert model.inputs[-1]["history"] == []
