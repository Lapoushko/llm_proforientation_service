import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from catalog_rag import knowledge_service
from catalog_rag.knowledge_db import migrate
from catalog_rag.programs import LocalPrograms, sync
from catalog_rag.records import Item
from catalog_rag.storage import save, load


def program(ref):
    return dict(id=ref, cipher="01.03.02", specialty="Информатика",
                profile="Технологии больших данных", studyForm={"title": "Очная"},
                studyLevel={"title": "Бакалавриат"}, department={"title": "Тест",
                "faculty": {"title": "Тест"}}, planIds=[2, 1])


def test_import_offline_and_paths(tmp_path, monkeypatch):
    path = tmp_path / "db"
    monkeypatch.setenv("CAREER_CATALOG_DB", str(path))
    monkeypatch.setenv("CAREER_CATALOG_STORAGE", "sqlite")
    monkeypatch.setenv("CAREER_EMBEDDINGS_PROVIDER", "local")
    monkeypatch.delenv("CAREER_CATALOG_MODEL", raising=False)
    role = Item(type="role", title="Инженер", hard="Big data", description="Тест",
                source="Должностные.docx / 1")
    article = Item(type="article", title="Big Data", description="Тест",
                   source="Контент_раздел_Развитие.xlsx / 2")
    items = [role, article]
    save(path, items)
    rows = [program("one"), program("two")]
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            migrate(db)
            assert sync(db, rows) == sync(db, rows) == 2
        for invalid in [[], rows[:1], [rows[0], rows[0]], [dict(rows[0], id="..")]]:
            with pytest.raises(ValueError), db:
                sync(db, invalid)
        assert db.execute("SELECT count(*) FROM edu_programs WHERE active=1").fetchone()[0] == 2
        changed = deepcopy(rows[:1])
        changed[0]["profile"] = "Big Data"
        with db:
            sync(db, changed, allow_shrink=True)
        assert db.execute("SELECT count(*) FROM edu_programs").fetchone()[0] == 2
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        save(path, items)
        assert LocalPrograms().paths(role.id) == [("leti:one", "big-data", article.id)]
        result = knowledge_service().retrieve("большие данные", ["program"])
        assert not result.cards and result.candidates[0].id == "leti:one"
        assert "Big Data" in result.candidates[0].title
        with db:
            migrate(db, down=True)
            assert db.execute("SELECT count(*) FROM edu_programs").fetchone()[0] == 2
            migrate(db)
        assert len(LocalPrograms().paths(role.id)) == 1
        assert len(load(path)) == 2
