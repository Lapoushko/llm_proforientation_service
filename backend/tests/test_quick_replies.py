import sqlite3
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from backend import demo
from backend.analytics import Snapshot, SQLiteStorage
from backend.quick_replies import TEXT, choose
from backend.search_cache import SearchCache
from backend.smoke_test import Model, TestClient, create_app, proposal

CHAT = "/api/v1/chat"


def post(client, text, sid=None):
    response = client.post(CHAT, json={"message": text, "session_id": sid})
    assert response.status_code == 200, response.text
    result = response.json()
    if sid:
        assert result["session_id"] == sid
    return result


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_METRICS_DB", ":memory:")
    monkeypatch.setenv("CAREER_METRICS_KEY", "fixture")
    file = tmp_path / "dialogs.sqlite3"
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(file))
    return file


def rows(path):
    with closing(sqlite3.connect(path)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute("SELECT * FROM dialogs")]


@pytest.fixture
def blocked(db, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Local reply invoked a remote dependency or catalog")

    cache = Mock(side_effect=unexpected)
    monkeypatch.setattr(SearchCache, "search", cache)
    model = SimpleNamespace(complete=AsyncMock(side_effect=unexpected))
    catalog = SimpleNamespace(search_catalog=Mock(side_effect=unexpected),
                              get_catalog_item=unexpected, snapshot=unexpected)
    with TestClient(create_app(model=model, catalog=catalog)) as client:
        yield client, model.complete, catalog.search_catalog, cache
    model.complete.assert_not_called()
    catalog.search_catalog.assert_not_called()
    cache.assert_not_called()


@pytest.mark.parametrize("text, category", [
    ("  ПРИВЕТ!!!  ", "greeting"), ("Добрый\u00a0 день…", "greeting"),
    ("здравствуйте", "greeting"), ("Привет ещё раз", "greeting"),
    ("Что ты умеешь?", "abilities"), ("Чем ты можешь помочь?", "abilities"),
    ("Зачем тебе мои интересы?", "interests"),
    ("Почему ты спрашиваешь о моих увлечениях?", "interests"),
    ("Что такое карта траектории?", "map"), ("Как работает карта развития?", "map"),
    ("Спасибо", "thanks"), ("Благодарю", "thanks"), ("Большое спасибо!", "thanks"),
    ("Давай сначала", "restart"), ("Начнем сначала", "restart"),
    ("Давай начнём заново", "restart"), ("Давай заново", "restart"),
    ("Пока", "goodbye"), ("До встречи", "goodbye"), ("До свидания", "goodbye"),
    ("С чего начать?", "opening"), ("Помоги определиться", "opening"),
    ("Как выбрать профессию?", "opening"),
])
def test_route_without_dependencies(blocked, db, text, category):
    client, *_ = blocked
    assert choose(text) == (category, TEXT[category])
    result = post(client, text)
    assert result["message"] == TEXT[category]
    assert result["status"] == "clarify" and result["hypotheses"] == []
    row, = rows(db)
    assert row["quick_replies"] == 1 and row["first_map_at"] is None


def test_no_partial_matching():
    for text in ("Привет, я увлекаюсь программированием", "Пока не знаю, чем хочу заниматься",
                 "Спасибо, а какие курсы Python существуют?", "Покажи мою карту",
                 "Мне нравится не SQL, а Java", "Давай сначала разберём Java",
                 "Не надо сначала", "Измени карту", "Привет! Посоветуй курсы"):
        assert choose(text) is None
    assert choose("Пока", previous="Как называется ваш проект — «Пока» или «День»?") is None
    assert choose("снова привет", previous="Как дела?")[0] == "return"
    assert choose("привет", has_map=True)[0] == "return"
    assert choose("Начне\u0308м сначала")[0] == "restart"


def test_control(blocked, db):
    client, llm, search, cache = blocked
    sid = None
    for text, category in zip(["Привет!", "Что ты умеешь?", "Спасибо", "Привет ещё раз", "Пока"],
                              ["greeting", "abilities", "thanks", "return", "goodbye"], strict=True):
        result = post(client, text, sid)
        sid = result["session_id"]
        assert result["message"] == TEXT[category]
    records = rows(db)
    row, = records
    totals = dict(dialogs=len(records), user=row["user_messages"], assistant=row["assistant_messages"],
                  quick=row["quick_replies"], llm=llm.call_count, searches=search.call_count,
                  cache_calls=cache.call_count, hits=row["cache_hits"], misses=row["cache_misses"],
                  maps=int(row["first_map_at"] is not None))
    print(totals)
    assert totals == dict(dialogs=1, user=5, assistant=5, quick=5, llm=0, searches=0,
                          cache_calls=0, hits=0, misses=0, maps=0)
    report = client.get("/api/v1/metrics", headers={"X-Metrics-Key": "fixture"}).json()
    assert report["sessions"] == 1 and report["messages"] == 5 and report["maps"] == 0
    assert report["counters"]["chat.quick_replies"] == 5
    assert sid.encode() not in db.read_bytes() and "Привет".encode() not in db.read_bytes()


def test_two_greetings_and_isolation(blocked, db):
    client, *_ = blocked
    first = post(client, "Привет")
    second = post(client, "Привет", first["session_id"])
    assert second["message"] == TEXT["return"]
    row, = rows(db)
    assert row["user_messages"] == row["assistant_messages"] == row["quick_replies"] == 2
    other = post(client, "Привет")
    assert other["message"] == first["message"] and other["session_id"] != first["session_id"]
    assert len(rows(db)) == 2
    assert client.post(CHAT, json={"message": "Привет", "session_id": "unknown"}).status_code == 404
    assert client.post(CHAT, json={"message": "Привет", "extra": 1}).status_code == 400


@pytest.mark.parametrize("text", [
    "Спасибо, а какие курсы Python существуют?", "Пока не знаю, чем хочу заниматься",
    "Привет, я увлекаюсь программированием",
])
def test_whole_message_goes_through_normal_route(text, db, monkeypatch):
    model = Model()
    model.complete = AsyncMock(wraps=model.complete)
    search = Mock(wraps=demo.search_catalog)
    monkeypatch.setattr(demo, "search_catalog", search)
    with TestClient(create_app(model=model, catalog=demo)) as client:
        post(client, text)
    data, = model.inputs
    assert data["message"] == text
    assert model.complete.await_count == 2  # Decision and mandatory review.
    if "программированием" in text:
        assert data["profile"]["interests"] == ["программированием"]
        assert data["stage"] == "explore"
    else:
        assert search.call_count == 2 and all(text in call.args[0] for call in search.call_args_list)
    row, = rows(db)
    assert row["quick_replies"] == 0 and row["user_messages"] == row["assistant_messages"] == 1


def test_map_and_profile_survive_local_turns(db, monkeypatch):
    model = Model()
    model.decision = dict(status="ready", message="", hypotheses=[
        proposal("role-1", "item-1"), proposal("role-2", "item-2")])
    with TestClient(create_app(model=model, catalog=demo)) as client:
        first = post(client, "Дай карту. Люблю SQL и VBA")
        sid = first["session_id"]
        before, = rows(db)
        assert before["first_map_at"] and first["status"] == "ready"
        with monkeypatch.context() as m:
            def stop(*args):
                pytest.fail("Unexpected model or search")
            m.setattr(model, "complete", stop)
            m.setattr(SearchCache, "search", stop)
            for text in ["Привет", "Спасибо", "До встречи", "Давай заново", "Давай сначала"]:
                response = post(client, text, sid)
                assert response["status"] == "clarify" and not response["hypotheses"]
                assert "checklist" not in response
            assert response["message"] == TEXT["restart_map"]
        after, = rows(db)
        for name in ("first_map_at", "stage", "status", "cache_hits", "cache_misses", "started"):
            assert before[name] == after[name]
        assert after["quick_replies"] == 5 and after["user_messages"] == 6
        assert client.get("/api/v1/metrics").json()["maps"] == 1
        model.decision = Model().decision
        post(client, "Покажи мою карту", sid)
        data = model.inputs[-1]
        assert data["previous_map"] and data["profile"]["interests"] == ["SQL", "VBA"]
        assert [h["user"] for h in data["history"]][-2:] == ["Давай заново", "Давай сначала"]
        post(client, "Мне нравится не SQL, а Java", sid)
        assert set(model.inputs[-1]["profile"]["interests"]) == {"Java", "VBA"}
        assert post(client, "Давай сначала", sid)["hypotheses"] == []
        final, = rows(db)
        assert final["first_map_at"] == before["first_map_at"] and final["user_messages"] == 9


def test_legacy_schema_and_replay(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("""CREATE TABLE dialogs (anonymous_id TEXT PRIMARY KEY, started REAL,
            last_active REAL, stage TEXT, user_messages INTEGER, assistant_messages INTEGER,
            profile_filled INTEGER, interests_selected INTEGER, first_map_at REAL,
            cache_hits INTEGER, cache_misses INTEGER, status TEXT)""")
        conn.execute("INSERT INTO dialogs VALUES ('old',1,2,'map',3,3,1,1,2,1,4,'ready')")
    snap = Snapshot(anonymous_id="new", user_messages=1, assistant_messages=1, quick_replies=1)
    for _ in range(2):
        SQLiteStorage(db).save(snap)
    saved = {row["anonymous_id"]: row for row in rows(db)}
    assert len(saved) == 2 and saved["old"]["first_map_at"] == 2
    assert saved["old"]["quick_replies"] == 0 and saved["new"]["quick_replies"] == 1


def test_storage_failure(db):
    store = SQLiteStorage(db / "absent" / "test.sqlite3")
    with TestClient(create_app(model=Model(), analytics=store)) as client:
        assert post(client, "Привет")["message"] == TEXT["greeting"]


def test_explanation_then_command(db, monkeypatch):
    model = Model()
    search = Mock(wraps=demo.search_catalog)
    monkeypatch.setattr(demo, "search_catalog", search)
    with TestClient(create_app(model=model, catalog=demo)) as client:
        first = post(client, "Что такое карта траектории?")
        assert first["message"] == TEXT["map"] and not model.inputs
        search.assert_not_called()
        post(client, "Покажи мою карту", first["session_id"])
        data, = model.inputs
        assert data["message"] == "Покажи мою карту" and search.call_count == 2
        row, = rows(db)
        assert row["first_map_at"] is None and row["quick_replies"] == 1
        assert row["user_messages"] == row["assistant_messages"] == 2
