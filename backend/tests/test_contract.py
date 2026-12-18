import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from backend import demo
from backend.main import create_app
from backend.gigachat import InvalidModelOutput
from backend.smoke_test import Model, proposal


CONTRACT = json.loads((Path(__file__).parents[2] / "API-CONTRACT.json").read_text("utf-8"))
CHAT = "/api/v1/chat"
CARD = "/api/v1/catalog/{item_id}"


def test_swagger_matches_contract_and_registered_public_routes():
    app = create_app(model=Model(), catalog=demo)
    with TestClient(app) as client:
        published = client.get("/openapi.json").json()
    assert published["paths"] == CONTRACT["paths"]
    assert published["components"] == CONTRACT["components"]
    assert published["servers"] == [{"url": "/"}]
    routes = {(r.path, method.lower()) for r in app.routes if r.path.startswith("/api/")
              for method in r.methods}
    assert routes == {(path, method) for path, methods in CONTRACT["paths"].items() for method in methods}


def check(response, status, path=CHAT):
    assert response.status_code == status
    operation = CONTRACT["paths"][path][response.request.method.lower()]
    body = operation["responses"][str(status)]["content"]["application/json"]
    validator = Draft202012Validator({"components": CONTRACT["components"], **body["schema"]})
    validator.validate(response.json())
    return response.json()


def test_contract_across_turns():
    model = Model()
    with TestClient(create_app(model=model, catalog=demo, demo_enabled=True)) as client:
        first = check(client.post(CHAT, json={"message": "SQL"}), 200)
        assert first["status"] == "clarify"
        request = {"session_id": first["session_id"], "message": "Дай карту SQL Excel"}
        model.decision = dict(status="ready", message="", hypotheses=[
            proposal("role-1", "item-1"), proposal("role-2", "item-2"),
        ])
        ready = check(client.post(CHAT, json=request), 200)
        assert ready["session_id"] == first["session_id"]
        assert ready["status"] == "ready"
        for hypothesis in ready["hypotheses"]:
            for record in [hypothesis["role"], *(step["item"] for step in hypothesis["steps"])]:
                card = check(client.get(CARD.format(item_id=record["id"])), 200, CARD)
                assert record.items() <= card.items()
        model.decision["hypotheses"] = []
        for expected in ("clarify", "clarify", "insufficient_catalog"):
            result = check(client.post(CHAT, json=request), 200)
            assert result["status"] == expected and not result["hypotheses"]
        check(client.get(CARD.format(item_id="unknown")), 404, CARD)
        check(client.post(CHAT, json={"message": " "}), 400)
        check(client.post(CHAT, json={"message": "SQL", "session_id": "missing"}), 404)


@pytest.mark.parametrize("decision", [None, {"status": "ready"}, {"status": "unknown"}])
def test_invalid_model_output_is_not_returned(decision):
    model = Model()
    model.decision = decision
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = check(client.post(CHAT, json={"message": "SQL"}), 200)
        assert result["status"] == "clarify" and not result["hypotheses"]
        assert len(model.inputs) == 2


def test_invalid_json_retries_once_without_duplicate_turn():
    class RecoveringModel(Model):
        attempts = 0

        async def complete(self, system, data):
            if isinstance(data, dict) and "history" in data:
                self.attempts += 1
                if self.attempts == 1:
                    raise InvalidModelOutput()
            return await super().complete(system, data)

    model = RecoveringModel()
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = check(client.post(CHAT, json={"message": "SQL"}), 200)
        assert result["status"] == "clarify"
        assert model.attempts == 2
        assert model.inputs[0]["history"] == []


def test_missing_empty_fields_preserve_real_reply():
    model = Model()
    model.decision = {"status": "clarify", "message": "Что вам понравилось в SQL?"}
    with TestClient(create_app(model=model, catalog=demo)) as client:
        reply = check(client.post(CHAT, json={"message": "SQL"}), 200)
        assert reply["message"] == model.decision["message"]
        assert len(model.inputs) == 1
        model.decision = dict(status="ready", hypotheses=[
            proposal("role-1", "item-1"), proposal("role-2", "item-2"),
        ])
        result = check(client.post(CHAT, json={"message": "Дай карту SQL Excel"}), 200)
        assert result["status"] == "ready" and len(model.inputs) == 2


def test_provider_failure_keeps_unavailable_message():
    from backend.gigachat import ProviderUnavailable

    class Unavailable(Model):
        async def complete(self, system, data):
            raise ProviderUnavailable()

    with TestClient(create_app(model=Unavailable(), catalog=demo)) as client:
        reply = check(client.post(CHAT, json={"message": "SQL"}), 503)
        assert reply["error"]["message"] == "Сервис временно недоступен. Попробуйте ещё раз."
