"""Offline contract tests for public metadata and local retrieval."""
import sqlite3
from contextlib import closing

import pytest

from catalog_rag import education, knowledge_service
from catalog_rag.fixture import demo_items
from catalog_rag.knowledge_db import migrate
from catalog_rag.programs import sync
from catalog_rag.storage import save


def test_foreign_plan_rows_are_ignored():
    row = dict(type="subject", planId=42, id=7, subject=" SQL ", code="A")
    data = dict(plan=dict(id=42, studyYear="2026"), planStrings=[
        row, dict(row, planId=5), dict(row, type="section")])
    assert education.subjects(data, 42) == [dict(ref=7, title="SQL", code="A", year="2026")]
    with pytest.raises(ValueError):
        education.subjects(data, 5)
    data["planStrings"].append(row)
    with pytest.raises(ValueError):
        education.subjects(data, 42)


def test_course_visibility(monkeypatch):
    row = dict(id=1, lessons_count=8, is_public=True, is_active=True, is_archived=False, title=" Введение в SQL ")
    result = dict(meta=dict(has_next=False), courses=[
        row, dict(row, id=2, is_public=False), dict(row, id=3, is_active=False),
        dict(row, id=4, is_archived=True), dict(row, id=5, lessons_count=0)])
    monkeypatch.setattr(education, "fetch", lambda url: result)
    monkeypatch.setattr(education.time, "sleep", lambda _: None)
    assert education.stepik([1, 2, 3, 4, 5]) == [
        dict(ref=1, title="Введение в SQL", paid=None, lessons=8, updated=None)]
    with pytest.raises(ValueError):
        education.stepik([1])
    result["meta"]["has_next"] = True
    with pytest.raises(ValueError):
        education.stepik([1, 2, 3, 4, 5])


def test_resource_lifecycle(tmp_path, monkeypatch):
    path = tmp_path / "catalog.db"
    monkeypatch.setenv("CAREER_CATALOG_DB", str(path))
    monkeypatch.setenv("CAREER_CATALOG_STORAGE", "sqlite")
    monkeypatch.setenv("CAREER_EMBEDDINGS_PROVIDER", "local")
    monkeypatch.delenv("CAREER_CATALOG_MODEL", raising=False)
    items = demo_items()
    items[0] = items[0].model_copy(update={"hard": "SQL"})
    save(path, items)
    program = dict(id="one", cipher="01.03.02", specialty="Информатика",
                   profile="SQL", studyForm={"title": "Очная"},
                   studyLevel={"title": "Бакалавриат"}, department={"title": "Тест",
                   "faculty": {"title": "Тест"}}, planIds=[1, 2])
    courses = {None: [dict(ref=i, title=f"SQL курс {i}", paid=False) for i in range(1, 5)]}
    subjects = {n: [dict(ref=n, title="Основы SQL")] for n in [1, 2]}
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            migrate(db)
            sync(db, [program])
            for _ in range(2):
                assert education.publish(db, False, "stepik", courses) == 4
                assert education.publish(db, False, "leti", subjects) == 2
        with pytest.raises(ValueError), db:
            education.publish(db, False, "leti", {1: subjects[1]})
        with pytest.raises(ValueError), db:
            education.publish(db, False, "stepik", {None: courses[None][:1]})
        with pytest.raises(sqlite3.IntegrityError), db:
            education.publish(db, False, "stepik", {None: courses[None]*2})
        assert db.execute("SELECT count(*) FROM edu_resources").fetchone()[0] == 6
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        with db:
            migrate(db, down=True)
            migrate(db)
        service = knowledge_service()
        step = service.plan(items[0].id)[0]["resources"]
        assert [c.kind for c in step.candidates] == ["course", "discipline", "program"]
        assert step.candidates[0].paid is False and step.candidates[1].paid is None
        assert step.cards[0]["id"] == items[2].id
        assert len(service.retrieve("SQL", ["discipline"]).candidates) == 1
        assert service.plan(items[0].id, ["SQL"]) == []
        with db:
            sync(db, [dict(program, planIds=[3])])
        assert not service.retrieve("SQL", ["discipline"]).candidates
