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
        request = {"session_id": first["session_id"], "message": "SQL Excel"}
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
        assert check(client.post(CHAT, json=request), 200)["status"] == "insufficient_catalog"
        check(client.get(CARD.format(item_id="unknown")), 404, CARD)
        check(client.post(CHAT, json={"message": " "}), 400)
        check(client.post(CHAT, json={"message": "SQL", "session_id": "missing"}), 404)


@pytest.mark.parametrize("decision", [None, {"status": "ready"}, {"status": "unknown"}])
def test_invalid_model_output_is_not_returned(decision):
    model = Model()
    model.decision = decision
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = check(client.post(CHAT, json={"message": "SQL"}), 503)
        assert result["error"]["code"] == "provider_unavailable"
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
