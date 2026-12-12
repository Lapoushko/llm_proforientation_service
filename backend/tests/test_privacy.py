import json

import pytest

from backend.smoke_test import Model, TestClient, create_app, demo
from backend.dialog import redact


def test_role_title_is_not_a_name():
    assert redact("Стажер Бизнес-анализ") == "Стажер Бизнес-анализ"


@pytest.mark.parametrize("text", [
    "Меня зовут Анна, увлекаюсь SQL и статистикой",
    "Меня зовут Анна и я изучаю SQL",
    "Я Иван Иванов, почта student@example.org, хочу изучать SQL",
    "ФИО: Иван Иванов; имя хоста: pc-01.local, хочу изучать SQL",
    "PersonID=71355, телефон +7 (999) 111-22-33, люблю SQL",
])
def test_redaction_before_search_model_and_history(monkeypatch, text):
    seen = []
    model = Model()
    search = demo.search_catalog

    def capture(query, types, limit):
        seen.append(query)
        return search(query, types, limit)

    monkeypatch.setattr(demo, "search_catalog", capture)
    with TestClient(create_app(model=model, catalog=demo)) as client:
        sid = client.post("/api/v1/chat", json={"message": text}).json()["session_id"]
        client.post("/api/v1/chat", json={"message": "А дальше?", "session_id": sid})
    for data in [*seen, model.inputs[0]["message"], model.inputs[1]["history"][0]["user"]]:
        assert "SQL" in data
    outgoing = json.dumps([seen, model.inputs], ensure_ascii=False)
    for value in ("Анна", "Иван", "student@", "pc-01", "71355", "999"):
        assert value not in outgoing
