import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from types import SimpleNamespace

import catalog_rag
from catalog_rag.fixture import demo_items
from catalog_rag.storage import save
from backend.analytics import Snapshot, SQLiteStorage
from backend.catalog import CatalogRecord
from backend.context import compact, update_profile
from backend.search_cache import SearchCache, Searches
from backend.smoke_test import Model, TestClient, create_app, demo, proposal

CHAT = "/api/v1/chat"


def test_cache_key_isolation_and_single_flight():
    calls = []
    cache, stats = SearchCache(), Searches()
    cat = SimpleNamespace(catalog_version="v1")

    def fetch(q, types, k, **filters):
        calls.append(1)
        return [{"id": "a"}]

    cat.search_catalog = fetch

    def search(q="sql", types=("course", "article"), k=2, scope="a", tag="public"):
        return cache.search(cat, q, types, k, scope, stats, {"tag": tag})

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(search, [" SQL ", "sql", "ＳＱＬ", "Sql"] * 5))
    results[0][0]["id"] = "changed"
    assert search(types=("article", "course")) == [{"id": "a"}]
    assert stats.hits == 20 and len(calls) == 1
    search(k=1)
    search(tag="other")
    search(types=("course",))
    search(scope="b")
    search("C++")
    search("C#")
    cat.catalog_version = "v2"
    search()
    assert stats.misses == len(calls) == 8


def test_expiry_eviction_and_degraded_cache(monkeypatch):
    monkeypatch.setenv("CAREER_CACHE_SIZE", "1")
    cache, stats = SearchCache(), Searches()

    def find(query):
        return cache.search(demo, query, ["role"], 1, "a", stats)

    find("SQL")
    find("VBA")
    find("SQL")
    assert len(cache.entries) == 1 and stats.misses == 3
    key = next(iter(cache.entries))
    cache.entries[key] = (0, [])
    assert find("SQL") and stats.misses == 4

    def broken(*args):
        raise OSError()

    monkeypatch.setattr(cache, "_write", broken)
    assert find("VBA")
    monkeypatch.setattr(cache, "_read", broken)
    assert find("SQL")


def test_actual_catalog_replacement(tmp_path, monkeypatch):
    path = tmp_path / "items.sqlite3"
    monkeypatch.setenv("CAREER_CATALOG_STORAGE", "sqlite")
    monkeypatch.setenv("CAREER_CATALOG_DB", str(path))
    monkeypatch.setenv("CAREER_EMBEDDINGS_PROVIDER", "local")
    monkeypatch.delenv("CAREER_CATALOG_MODEL", raising=False)
    monkeypatch.setattr(catalog_rag, "_catalog", None)
    monkeypatch.setattr(catalog_rag, "_revision", None)
    cache, stats = SearchCache(), Searches()

    def find():
        return cache.search(catalog_rag.snapshot(), "SQL", ["role"], 2, "a", stats)

    save(path, demo_items())
    assert find() and find()
    save(path, demo_items()[1:])
    os.utime(path, (1700000000, 1700000000))
    assert not find()
    assert (stats.hits, stats.misses) == (1, 2)


def test_corrections_and_details():
    profile, _ = update_profile({}, "Люблю SQL и Python. Умею Kotlin. Участвовал в олимпиаде")
    duplicate, changed = update_profile(profile, "Люблю SQL")
    assert profile == duplicate and not changed
    profile, _ = update_profile(profile, "Олимпиада была по информатике")
    assert profile["experience"] == ["олимпиада по информатике"]
    profile, changed = update_profile(profile, "Я перепутал, олимпиада была по математике")
    assert changed and profile["experience"] == ["олимпиада по математике"]
    profile, changed = update_profile(profile, "Мне нравится не SQL, а Java")
    assert changed and set(profile["interests"]) == {"Python", "Java"}
    assert profile["skills"] == ["Kotlin"] and profile["missing_fields"] == ["goal"]
    profile, _ = update_profile(profile, "Хочу стать аналитиком")
    assert not profile["missing_fields"]


def test_cap_dedup_and_ranking(monkeypatch):
    monkeypatch.setenv("CAREER_CONTEXT_CHARS", "6000")
    monkeypatch.setenv("CAREER_CONTEXT_TURNS", "3")
    rows = {}
    for n in range(20):
        title = "SQL" if n in (1, 2) else f"Карточка {n}"
        rows[str(n)] = CatalogRecord(id=str(n), url=f"/catalog/{n}", title=title,
            description="a" * 680, type="course", source="fixture", link_kind="prototype")
    data = dict(message="SQL", profile={}, previous_map=[], roles=[], materials=[],
                history=[{"user": "u" * 800, "assistant": "a" * 800}] * 10)
    selected = compact(data, rows, lambda x: x)
    assert list(selected)[0] == "1" and "2" not in selected
    assert len(json.dumps(data, ensure_ascii=False)) <= 6000
    assert len(data["history"]) == 3 and len(selected) <= 8


def test_persistent_anonymous_funnel(tmp_path):
    path = tmp_path / "dialog.sqlite3"
    model = Model()
    model.decision["message"] = "Могу составить карту. Продолжим?"
    with TestClient(create_app(model=model, catalog=demo, analytics=SQLiteStorage(path))) as c:
        def post(text, sid=None):
            result = c.post(CHAT, json={"message": text, "session_id": sid})
            assert result.status_code == 200
            return result.json()

        sid = post("Люблю SQL и VBA")["session_id"]
        for text in ["Люблю SQL и VBA", "Здравствуйте снова", "Умею SQL",
                     "Работал с VBA", "Хочу стать аналитиком", "Точнее, люблю VBA"]:
            assert post(text, sid)["session_id"] == sid
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT first_map_at FROM dialogs").fetchone() == (None,)
            model.decision = dict(status="ready", message="", hypotheses=[
                proposal("role-1", "item-1"), proposal("role-2", "item-2")])
            assert post("SQL VBA", sid)["status"] == "ready"
            first = db.execute("SELECT first_map_at FROM dialogs").fetchone()[0]
            assert first and post("SQL VBA", sid)["status"] == "ready"
            model.decision = Model().decision
            post("PRIVATE-MARKER SQL")
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("""SELECT count(*), count(first_map_at),
            avg(user_messages+assistant_messages) FROM dialogs""").fetchone()
        assert rows == (2, 1, 10)
        row = db.execute("""SELECT first_map_at, user_messages, assistant_messages, profile_filled,
            interests_selected, cache_hits, cache_misses FROM dialogs WHERE first_map_at IS NOT NULL""").fetchone()
        assert row[:5] == (first, 9, 9, 1, 1)
        assert row[5] >= 2 and row[6] >= 2
    assert sid.encode() not in path.read_bytes() and b"PRIVATE-MARKER" not in path.read_bytes()


def test_storage_failure_and_late_snapshots(tmp_path):
    store = SQLiteStorage(tmp_path / "bad" / "missing.sqlite3")
    with TestClient(create_app(model=Model(), catalog=demo, analytics=store)) as c:
        assert c.post(CHAT, json={"message": "SQL"}).status_code == 200
    store = SQLiteStorage(tmp_path / "real.sqlite3")
    store.save(Snapshot(anonymous_id="test", user_messages=3))
    store.save(Snapshot(anonymous_id="test", user_messages=1))
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT user_messages FROM dialogs").fetchone() == (3,)


def test_profile_revision_invalidates_old_scope_and_refills(tmp_path):
    path = tmp_path / "changes.sqlite3"
    model = Model()
    with TestClient(create_app(model=model, catalog=demo, analytics=SQLiteStorage(path))) as client:
        sid = None
        for text in ["Люблю SQL", "Люблю SQL", "Точнее, люблю VBA", "Точнее, люблю SQL"]:
            answer = client.post(CHAT, json={"message": text, "session_id": sid}).json()
            sid = answer["session_id"]
        assert model.inputs[-1]["profile"]["interests"] == ["SQL"]
        assert not model.inputs[-1]["history"]
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT user_messages, cache_hits, cache_misses FROM dialogs").fetchall() == [(4, 2, 6)]


def test_more_than_history_window_and_no_map(tmp_path):
    store = SQLiteStorage(tmp_path / "long.sqlite3")
    model = Model()
    with TestClient(create_app(model=model, catalog=demo, analytics=store)) as client:
        sid = None
        for text in ["Люблю SQL"] + ["Какие роли подходят?"] * 14:
            response = client.post(CHAT, json={"session_id": sid, "message": text}).json()
            sid = response["session_id"]
        assert len(model.inputs[-1]["history"]) == 2
        assert model.inputs[-1]["profile"]["interests"] == ["SQL"]
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT user_messages, assistant_messages, first_map_at FROM dialogs").fetchall() == [
            (15, 15, None)]
