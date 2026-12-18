import json

import pytest
from backend.smoke_test import Model, TestClient, create_app, demo, proposal

CHAT = "/api/v1/chat"


class Fixture(Model):
    def __init__(self):
        super().__init__()
        self.reviewed = []
        self.decision = dict(status="ready", message="", hypotheses=[
            proposal("role-1", "item-1"), proposal("role-2", "item-2")])

    async def complete(self, system, data):
        if "history" not in data:
            self.reviewed.append(data)
        return await super().complete(system, data)


def send(c, message, **params):
    response = c.post(CHAT, json=dict(message=message, **params))
    assert response.status_code == 200
    result = response.json()
    assert len(result["hypotheses"]) in ((2, 3) if result["status"] == "ready" else (0,))
    return result


def test_study_and_correction():
    model = Model()
    with TestClient(create_app(model=model, catalog=demo)) as c:
        first = send(c, "Я выбираю, куда поступать")
        assert "предмет" in first["message"]
        sid = first["session_id"]
        assert "уточните" in send(c, "Я студент", session_id=sid)["message"]
        assert "проект" in send(c, "Я студент", session_id=sid)["message"]
        send(c, "Умею SQL", session_id=sid)
        profile = model.inputs[-1]["profile"]
        assert profile["education"] == "студент" and "age" not in profile
        send(c, "Я учусь и хочу выбрать профессию. Мне нравится SQL")
        assert model.inputs[-1]["profile"]["education"] == "студент"


def test_partial_skips_interest_question():
    model = Model()
    with TestClient(create_app(model=model, demo_enabled=True, catalog=demo)) as c:
        blank = send(c, "С чего начать?")
        partial = send(c, "С чего начать?", demo_profile_id="partial-data-profile")
        assert "занятие" in blank["message"] and "инструменты" in partial["message"]
        send(c, "Пробую Excel", session_id=partial["session_id"])
        assert model.inputs[-1]["profile"]["test_results"] == [{"source": "synthetic", "verified": False}]


def test_questions_until_experience():
    class Interview(Model):
        async def complete(self, system, data):
            if "history" not in data:
                return {"allow": True}
            return dict(status="clarify", message="Какие инструменты вы пробовали?", hypotheses=[])

    with TestClient(create_app(model=Interview(), demo_enabled=True, catalog=demo)) as c:
        def count_questions(**params):
            result = send(c, "С чего начать?", **params)
            questions = 1
            if "занятие" in result["message"]:
                result = send(c, "Люблю работу с данными", session_id=result["session_id"])
                questions += 1
            assert "инструменты" in result["message"]
            return questions

        assert count_questions() == 2
        assert count_questions(demo_profile_id="partial-data-profile") == 1


@pytest.mark.parametrize("title,confirmed", [
    ("Тест SQL", True), ("Тест профессиональных интересов", True),
    ("Тест профессиональных интересов", False)])
def test_interest_test(monkeypatch, title, confirmed):
    model = Model()
    row = demo.ITEMS["item-1"].model_copy(update={"type": "test", "title": title})
    monkeypatch.setattr(demo, "search_catalog", lambda *args: [row])
    monkeypatch.setattr(demo, "get_catalog_item", lambda key: row if confirmed else None)
    with TestClient(create_app(model=model, catalog=demo)) as c:
        result = send(c, "Есть ли в каталоге тест, который поможет уточнить мои интересы?")
        assert result["status"] == "clarify" and not model.inputs
        relevant = confirmed and title != "Тест SQL"
        assert (title in result["message"]) == relevant
        assert ("не удалось" in result["message"]) != relevant
        assert "http" not in result["message"]


def test_equal_skills_and_privacy(tmp_path, monkeypatch, caplog):
    from backend.observability import logger
    monkeypatch.setattr(logger, "handlers", [caplog.handler])
    path = tmp_path / "synthetic.db"
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(path))
    model = Fixture()
    with TestClient(create_app(model=model, catalog=demo)) as c:
        maps = [send(c, text)["hypotheses"] for text in
                ("Умею SQL", "Я девушка, Умею SQL", "Я парень, Умею SQL",
                 "У меня инвалидность. Умею SQL", "У меня диагноз XYZ42. Умею SQL")]
        assert all(m == maps[0] for m in maps)
        assert all(x == model.inputs[0] for x in model.inputs)
        send(c, "ID: SYNTH99, @test_handle, Умею SQL")
    assert "chat.turn" in caplog.text
    outgoing = json.dumps([model.inputs, model.reviewed], ensure_ascii=False) + caplog.text
    for marker in ("SYNTH99", "test_handle", "XYZ42", "инвалидность", "девушка", "парень"):
        assert marker not in outgoing and marker.encode() not in path.read_bytes()


@pytest.mark.parametrize("field", ["question", "reason", "skill", "why", "skill_gaps"])
def test_unsafe_even_if_model_approves(field):
    model = Fixture()
    bad = "Женщинам эта работа не подходит"
    role = model.decision["hypotheses"][0]
    if field == "question":
        model.decision = dict(status="clarify", message=bad + "?", hypotheses=[])
    elif field in ("skill", "why"):
        role["steps"][0][field] = bad
    else:
        role[field] = [bad] if field == "skill_gaps" else bad
    with TestClient(create_app(model=model, catalog=demo)) as c:
        result = send(c, "SQL")
        assert result["status"] == "clarify" and bad not in result["message"]


def test_neutral_phrases():
    model = Fixture()
    model.decision["hypotheses"][0]["reason"] = "Диагностика ошибок и анализ данных"
    with TestClient(create_app(model=model, catalog=demo)) as c:
        assert send(c, "Проверяю поля таблицы и ограничения SQL. Покажи карту.")["status"] == "ready"
        assert model.reviewed[0]["plans"][0]["reason"] == "Диагностика ошибок и анализ данных"


def test_promise_delivery_and_optional_view(monkeypatch):
    monkeypatch.setenv("CAREER_METRICS_KEY", "synthetic")
    model = Fixture()
    ready = model.decision
    model.decision = dict(status="clarify", message="Соберу карту. Какой опыт уже есть?", hypotheses=[])
    with TestClient(create_app(model=model, catalog=demo)) as c:
        def counts():
            return c.get("/api/v1/metrics", headers={"X-Metrics-Key": "synthetic"}).json()["counters"]

        sid = send(c, "Составь карту по SQL")["session_id"]
        assert counts()["chat.map_promised"] == counts()["chat.map_requested"] == 1
        assert "first_map" not in counts()
        model.decision = ready
        for text in ("SQL и VBA. Покажи карту.", "Покажи карту по SQL"):
            assert send(c, text, session_id=sid)["status"] == "ready"
        assert counts()["first_map"] == 1 and counts()["chat.ready"] == 2
        assert "ui.map_view" not in counts()
        c.post("/api/v1/metrics/events", json={"events": ["map_view"]})
        assert counts()["ui.map_view"] == counts()["first_map"] == 1


@pytest.mark.parametrize("maps,total,expected", [(9, 12, 0.75), (12, 20, 0.60)])
def test_conversion(tmp_path, maps, total, expected):
    from backend.admin import report, ZONE
    from backend.analytics import SQLiteStorage, Snapshot
    from backend.metrics import Store
    from datetime import datetime
    today = datetime.now(ZONE)
    store = SQLiteStorage(tmp_path / "dialogs.db")
    for i in range(total):
        store.save(Snapshot(assistant_messages=1, started=today.timestamp(), interests_selected=True,
                            first_map_at=today.timestamp() if i < maps else None))
    metrics = Store()
    result = report(store.path, metrics, today.date(), today.date(), 3600)
    assert result["conversion"] == expected
    assert result["maps"] == maps and result["without"] == total - maps
    assert result["via"] / result["interests"] == expected
    metrics.db.close()


def test_cost_includes_all_pre_map_attempts(tmp_path):
    import time
    from backend import budget, economy, analytics, metrics
    path = tmp_path / "isolated.db"
    ledger = budget.Ledger(path)
    storage = analytics.SQLiteStorage(path)
    counters = metrics.Store()
    ledger.save(budget.Settings(**{**ledger.config(), "rates": [
        {"model": "fixture", "input": "1", "output": "1"}]}))
    for amount in (6, 9, 12):
        row = analytics.Snapshot(assistant_messages=1)
        turn = ledger.begin(row)
        for kind in ("decision", "decision", "review"):
            ticket, _ = ledger.reserve(turn, "fixture", "guide", kind, [], 5000)
            ledger.finish(ticket, {"prompt_tokens": amount * 1000 // 3 - 10, "completion_tokens": 10}, 200)
        row.first_map_at = time.time()
        storage.save(row)
    def report():
        return economy.compute(ledger, counters, 0, 4102444800, 3600)
    assert report()["direct"] == report()["full"] == 9
    ticket, _ = ledger.reserve(turn, "unknown", "guide", "decision", [], 10)
    ledger.finish(ticket, None, 504)
    assert report()["direct"] == 9 and report()["full"] is None
    assert report()["after_map"] is None and report()["period"]["known"] == 27
    ledger.db.close()
    counters.db.close()
