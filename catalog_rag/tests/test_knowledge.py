"""P0 tests use synthetic fixtures and no external network."""
import json
import sqlite3
from contextlib import closing
from io import BytesIO
from unittest.mock import MagicMock

import pytest

from catalog_rag.fixture import demo_items
from catalog_rag.knowledge import Knowledge, LetiPrograms
from catalog_rag.knowledge_db import TABLES, migrate
from catalog_rag.search import Catalog
from catalog_rag.skills import SkillGraph, skills
from catalog_rag.storage import load, save


def test_graph_projection_roundtrip(tmp_path):
    path = tmp_path / "catalog.db"
    items = demo_items()
    save(path, items)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            before = db.execute("SELECT * FROM catalog ORDER BY id").fetchall()
            first = migrate(db)
            assert migrate(db) == first
            assert first["kg_items"] == len(items)
            assert first["kg_edges"] > 0
        save(path, items)
        assert db.execute("SELECT count(*) FROM kg_edges").fetchone()[0] == first["kg_edges"]
        with pytest.raises(sqlite3.IntegrityError):
            save(path, items + [items[0]])
        assert db.execute("SELECT * FROM catalog ORDER BY id").fetchall() == before
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        save(path, items[:1])
        assert db.execute("SELECT id FROM kg_items").fetchall() == [(items[0].id,)]
        with db:
            migrate(db, down=True)
            migrate(db, down=True)
        assert not db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'kg_%'").fetchall()
        assert load(path) == items[:1]


def test_aliases_and_gaps():
    assert skills("Питон, ПАЙТОН, Python, PostgreSQL, JS, C++") == {
        "python", "postgres", "javascript", "cpp"}
    assert not skills("NoSQL JavaScriptXYZ SQLAlchemy")
    items = demo_items()
    items[0] = items[0].model_copy(update={"hard": "Python Excel SQL основы статистики"})
    catalog = Catalog(items)
    service = Knowledge(catalog)
    plan = service.plan(items[0].id, ["питон", "Excel"])
    assert [s["skill"] for s in plan] == ["sql", "statistics"]
    assert plan[0]["evidence"].required is None
    assert plan[0]["resources"].cards[0]["id"] == items[2].id
    assert "python" in catalog.graph.evidence(items[0].id)
    assert catalog.search_catalog("эс кью эль", ["article"], 1)[0]["id"] == items[2].id
    assert SkillGraph.learning_order(["numpy", "pandas"], set()) == ["python", "numpy", "pandas"]
    assert SkillGraph.learning_order(["numpy"], {"python"}) == ["numpy"]


def test_local_first_and_fallback():
    adapter = MagicMock(key="leti", kind="program", offline=False)
    adapter.search.side_effect = TimeoutError()
    service = Knowledge(Catalog(demo_items()), [adapter])
    query = "SQL, student@example.org"
    local = service.retrieve(query, ["article", "program"], 1)
    adapter.search.assert_not_called()
    partial = service.retrieve(query, ["article", "program"], 1, refresh=True)
    assert partial.cards == local.cards and partial.unavailable == ["leti"]
    adapter.search.assert_called_once_with(frozenset({"sql"}), 1)
    assert not partial.candidates
    assert service.retrieve(query, ["program"]).unavailable == ["leti"]
    with pytest.raises(ValueError):
        Knowledge(Catalog([]), [MagicMock(key="unknown")])


def test_leti_validation_and_cache(monkeypatch):
    rows = [{"id": "a", "specialty": "Информатика", "profile": "SQL"},
            {"id": "b", "specialty": "Информатика", "profile": "SQL"},
            {"id": "../x", "specialty": "SQL"}, {"id": "d", "specialty": "Музыка"}]
    request = MagicMock(side_effect=lambda *a, **kw: BytesIO(json.dumps(rows).encode()))
    monkeypatch.setattr("catalog_rag.knowledge.urlopen", request)
    adapter = LetiPrograms()
    service = Knowledge(Catalog([]), [adapter])
    result = service.retrieve("SQL", ["program"])
    assert [c.id for c in result.candidates] == ["leti:a"]
    assert not result.cards
    assert service.retrieve("информатика", ["program"]).candidates
    assert request.call_count == 1
    request.side_effect = TimeoutError()
    adapter.expires = 0
    failed = service.retrieve("SQL", ["program"])
    assert not failed.candidates and failed.unavailable == ["leti"]


def test_pangolin_statements():
    db = MagicMock()
    items = demo_items()
    db.execute.return_value.fetchall.side_effect = [
        [(i.id, i.model_dump()) for i in items],
        [], [("leti:test", "Информатика", "SQL")],
    ]
    migrate(db, pg=True)
    sql = [call.args[0] for call in db.execute.call_args_list]
    assert any("REFERENCES career_rag.catalog(id)" in statement for statement in sql)
    assert all("career_rag." in statement for statement in sql)
    inserts = db.cursor.return_value.executemany.call_args_list
    assert len(inserts) == len(TABLES) + 2
    assert all("%s" in c.args[0] and "?" not in c.args[0] for c in inserts)
