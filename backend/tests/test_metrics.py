import json

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from backend import demo, metrics
from backend.main import create_app
from backend.smoke_test import Model, proposal

URL = "/api/v1/metrics"
AUTH = {"X-Metrics-Key": "private-key"}
CHAT = "/api/v1/chat"


@pytest.fixture
def database(tmp_path, monkeypatch):
    file = tmp_path / "report.sqlite3"
    monkeypatch.setenv("CAREER_METRICS_DB", str(file))
    monkeypatch.setenv("CAREER_METRICS_KEY", "private-key")
    return file


def test_funnel_and_privacy(database, monkeypatch):
    model = Model()
    clock = [5000]
    monkeypatch.setattr(metrics, "hour", lambda: clock[0])
    with TestClient(create_app(model=model, catalog=demo)) as c:
        assert c.get(URL).json()["conversion"] is None
        first = c.post(CHAT, json={"message": "PRIVATE-SQL"}).json()
        clock[0] += 1
        model.decision = dict(status="ready", message="", hypotheses=[
            proposal("role-1", "item-1"), proposal("role-2", "item-2")])
        for question in ("Дай карту SQL Excel", "SQL VBA"):
            r = c.post(CHAT, json={"session_id": first["session_id"], "message": question})
            assert r.json()["status"] == "ready"
        assert c.get(URL + "?hours=1").json()["converted"] == 0
        assert c.post(CHAT, json={"message": ""}).status_code == 400
        assert c.get("/api/v1/catalog/item-1").status_code == 200
        assert c.get(URL, headers={"X-Metrics-Key": "wrong"}).status_code == 403
        assert c.get(URL + "?hours=0").status_code == 400
        public = c.get(URL).json()
        assert "counters" not in public and "hourly" not in public
        assert public["messages"] == 3 and public["maps"] == 2
        assert public["sessions"] == public["converted"] == public["conversion"] == 1
        report = c.get(URL, headers=AUTH).json()
        assert report["avg_turns_to_map"] == 2 and report["error_rate"] == .25
        assert report["counters"]["catalog.type.article"] == 1
        assert report["counters"]["role.role-1"] == 2
        assert report["counters"]["rag.searches"] >= 1
        schema = c.get("/openapi.json").json()["paths"][URL]["get"]["responses"]["200"]
        for data in (public, report):
            Draft202012Validator(schema["content"]["application/json"]["schema"]).validate(data)
    for secret in ("PRIVATE-SQL", first["session_id"], "private-key"):
        assert secret not in json.dumps(report)
        assert secret.encode() not in database.read_bytes()


def test_events_restart_and_retention(database, monkeypatch):
    clock = [2000]
    monkeypatch.setattr(metrics, "hour", lambda: clock[0])
    with TestClient(create_app(model=Model(), catalog=demo)) as c:
        for bad in ([], ["unknown"], ["visit"] * 21, [123]):
            assert c.post(URL + "/events", json={"events": bad}).status_code == 400
        assert c.post(URL + "/events", json={"events": ["visit"], "text": "x"}).status_code == 400
        assert c.post(URL + "/events", json={"events": ["visit", "export_pdf"]}).status_code == 204
    with TestClient(create_app(model=Model(), catalog=demo)) as c:
        assert c.get(URL, headers=AUTH).json()["counters"]["ui.export_pdf"] == 1
        clock[0] += 720
        c.post(URL + "/events", json={"events": ["reset"]})
        assert c.get(URL + "?hours=720", headers=AUTH).json()["counters"] == {"ui.reset": 1}


def test_usage_without_provider_calls(database):
    class UsageModel(Model):
        async def complete(self, system, data):
            metrics.usage("decision", {"total_tokens": 20, "prompt_tokens": 12, "completion_tokens": 8})
            return await super().complete(system, data)

    model = UsageModel()
    model.fail = True
    with TestClient(create_app(model=model, catalog=demo)) as c:
        assert c.post(CHAT, json={"message": "SQL Excel"}).status_code == 503
        data = c.get(URL, headers=AUTH).json()
        assert data["sessions"] == 0 and data["counters"]["llm.decision.total_tokens"] == 20
        assert data["counters"]["chat.unavailable"] == 1
