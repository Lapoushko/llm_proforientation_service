"""Offline GigaChat HTTP contract with real catalog adapters and isolated storage."""
import asyncio
from contextlib import closing
import json
import sqlite3

import httpx

import catalog_rag
from catalog_rag.education import publish
from catalog_rag.knowledge_db import migrate
from catalog_rag.programs import sync
from catalog_rag.records import Item
from catalog_rag.storage import save
from backend.dialog import answer
from backend.gigachat import GigaChat


def test_learning_decision_and_review(tmp_path, monkeypatch):
    dbpath = tmp_path / "snapshot.db"
    monkeypatch.setenv("CAREER_CATALOG_DB", str(dbpath))
    monkeypatch.setenv("CAREER_CATALOG_STORAGE", "sqlite")
    monkeypatch.setenv("CAREER_EMBEDDINGS_PROVIDER", "local")
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-only")
    for key in ["CAREER_LOCAL_GUIDE", "GIGACHAT_CA_BUNDLE", "CAREER_CATALOG_MODEL"]:
        monkeypatch.delenv(key, raising=False)
    items = [Item(type="role", title="Аналитик "+key, hard=key+" Excel",
                  description=key, source="Должностные.docx / "+key) for key in ("SQL", "Python")]
    save(dbpath, items)
    with closing(sqlite3.connect(dbpath)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        migrate(db)
        sync(db, [dict(id="one", cipher="01.03.02", specialty="Информатика",
             profile="SQL", studyForm={"title": "Очная"}, studyLevel={"title": "Бакалавриат"},
             department={"title": "Тест", "faculty": {"title": "Тест"}}, planIds=[1])])
        publish(db, False, "leti", {1:[dict(ref=1, title="Практика SQL")]})
        publish(db, False, "stepik", {None:[dict(ref=1, title="Основы SQL", paid=False),
                                            dict(ref=2, title="Основы Python", paid=True)]})
    seen = []

    def respond(request):
        if request.url.path.endswith("/oauth"):
            return httpx.Response(200, json={"access_token":"fake", "expires_at":4102444800000})
        payload = json.loads(request.content)["messages"][1]["content"]
        data = json.JSONDecoder().raw_decode(payload)[0]
        seen.append(data)
        if "history" in data:
            assert len(data["roles"]) == 2
            assert all(len(r["learning"]) == 1 for r in data["roles"])
            assert {m["id"]: m["role_ids"] for m in data["materials"]} == {
                "stepik-1": [items[0].id], "stepik-2": [items[1].id]}
            assert "Практика SQL" in payload
            assert "https://" not in payload
            assert {c["id"] for c in data["materials"]} == {"stepik-1","stepik-2"}
            result = dict(status="ready", message="Выберите план", hypotheses=[
                dict(role_id=r.id, reason="Тема из профиля",
                     steps=[dict(item_id=f"stepik-{i}", skill=r.description, why="Изучите пример")])
                for i,r in enumerate(items,1)])
        else:
            result = {"allow":True}
        return httpx.Response(200, json={"choices":[{"message":{"content":json.dumps(result)}}]})

    async def check():
        model = GigaChat()
        await model.close()
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as model.client:
            return await answer(model, catalog_rag, [], "Предложи SQL и Python", {"skills":["Excel"]})

    status, _, rows = asyncio.run(check())
    assert status == "ready" and len(seen) == 2 and "plans" in seen[-1]
    assert rows[0]["learning"][0]["discipline"] == "Практика SQL"
    assert rows[1]["learning"][0]["terms"] == "Stepik · платный"
    assert rows[0]["steps"][0]["item"]["url"] == "https://stepik.org/course/1/promo"
    assert catalog_rag.get_catalog_item("stepik-999") is None

def test_graph_filters_and_shared_prompt():
    from backend.catalog import CatalogRecord, STEP_TYPES
    from backend.context import compact
    from backend.dialog import SPECIALIZED_MATERIALS, retrieve_role_materials
    from backend.learning import filter_routes

    def card(key, title, kind):
        return CatalogRecord(id=key, title=title, type=kind, description=title, source="test",
                             url="/catalog/"+key, link_kind="prototype")

    role = card("role", "Аналитик SQL", "role")
    local = card("sber", "Запросы SQL", "article")
    course = card("online", "Введение в SQL", "course")
    blocked = card("test", "Автотесты SQL", "course")
    candidates = {c.id: c for c in (role, local)}
    raw = {"role": [
        dict(skill="Python", key="python", materials=[]),
        dict(skill="SQL", key="sql", materials=[blocked.model_dump()],
             course=course.model_dump(), discipline="Python для SQL")]}
    routes = filter_routes(raw, STEP_TYPES, ["python"], candidates, SPECIALIZED_MATERIALS)
    assert len(routes["role"]) == 1
    assert "discipline" not in routes["role"][0] and not routes["role"][0]["materials"]
    pool, links = retrieve_role_materials(candidates, lambda *args: [], STEP_TYPES, ["python"], routes)
    assert links == {"role": {"sber", "online"}}
    data = dict(roles=[], materials=[], message="SQL", profile={}, history=[], previous_map=[])
    compact(data, pool, str, routes=routes, role_materials=links)
    assert data["roles"][0]["learning"][0]["stepik"] == course.title
    assert {c["id"] for c in data["materials"]} == {"sber", "online"}
    assert all(c["role_ids"] == ["role"] for c in data["materials"])
