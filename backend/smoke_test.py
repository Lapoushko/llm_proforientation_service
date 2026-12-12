from fastapi.testclient import TestClient

from backend import demo
from backend.main import create_app
from backend.gigachat import ProviderUnavailable


class Model:
    def __init__(self):
        self.decision = {"status": "clarify", "message": "А что вас интересует в SQL?", "hypotheses": []}
        self.allow = True
        self.fail = False
        self.inputs = []

    async def complete(self, system, data):
        if self.fail:
            raise ProviderUnavailable()
        if isinstance(data, dict) and "history" in data:
            self.inputs.append(data)
            return self.decision
        return {"allow": self.allow}


def proposal(role, item):
    return {"role_id": role, "reason": "Интерес к данным", "skill_gaps": ["SQL"],
            "steps": [{"item_id": item, "skill": "SQL", "why": "Практика запросов"}]}


def smoke():
    model = Model()
    with TestClient(create_app(model=model, catalog=demo, demo_enabled=True)) as client:
        endpoint = "/api/v1/chat"
        assert client.post(endpoint, json={"message": " "}).status_code == 400
        assert client.post(endpoint, json={"session_id": "missing", "message": "ok"}).status_code == 404
        first = client.post(endpoint, json={"message": "Мой email a@example.org. Интересен SQL.",
                                             "demo_profile_id": "partial-data-profile"}).json()
        assert first["status"] == "clarify"
        assert model.inputs[-1]["profile"]["test_results"]
        assert "a@example.org" not in model.inputs[-1]["message"]
        second = client.post(endpoint, json={"message": "Новая беседа"}).json()
        assert first["session_id"] != second["session_id"]
        assert not model.inputs[-1]["history"] and not model.inputs[-1]["profile"]
        followup = {"session_id": first["session_id"], "message": "Хочу анализировать данные"}
        model.decision = {"status": "ready", "message": "bad.example",
                          "hypotheses": [proposal("role-1", "item-1"), proposal("role-2", "item-2")]}
        ready = client.post(endpoint, json=followup).json()
        assert ready["status"] == "ready" and len(ready["hypotheses"]) == 2, ready
        assert model.inputs[-1]["history"][0]["assistant"] == first["message"]
        assert client.get("/api/v1/catalog/item-1").json()["url"] == "/catalog/item-1"
        assert client.get("/api/v1/catalog/absent").status_code == 404
        model.allow = False
        assert client.post(endpoint, json=followup).json()["status"] == "clarify"
        model.allow = True
        model.decision["hypotheses"][0]["steps"][0]["item_id"] = "invented-id"
        assert client.post(endpoint, json=followup).json()["status"] == "insufficient_catalog"
        model.fail = True
        failed = client.post(endpoint, json={**followup, "message": "Интересен ещё и Python"})
        assert failed.status_code == 503 and failed.json()["error"]["code"] == "provider_unavailable"
        model.fail = False
        assert client.post(endpoint, json=followup).status_code == 200
    print("backend API smoke checks passed")


if __name__ == "__main__":
    smoke()
