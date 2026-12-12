"""Тесты работают на синтетических данных, без партнёрских файлов и сети."""

from concurrent.futures import ThreadPoolExecutor
from sqlite3 import IntegrityError

import pytest
from docx import Document
from openpyxl import Workbook

import catalog_rag
from catalog_rag.fixture import demo_items
from catalog_rag.importers import load_sources
from catalog_rag.search import Catalog
from catalog_rag.storage import load, save


def test_import_and_rebuild(tmp_path):
    doc = Document()
    doc.add_paragraph("1: Стажёр Java")
    doc.add_paragraph("Образование: высшее")
    doc.add_paragraph("Знания и навыки: Hard: Java, SQL Soft: коммуникация")
    doc.add_paragraph("Знание языков: B1")
    doc.add_paragraph("Должностные обязанности: разработка")
    doc.save(tmp_path / "Должностные.docx")

    book = Workbook()
    sheet = book.active
    sheet.append(["Heading"])
    sheet.append(["Заголовок"])
    sheet.append(["name", "type", "description", "shortDescription"])
    sheet.append(["Вводный SQL", "Видео", None, "Запросы"])
    sheet.append(["Разбор Java", "Статья", "Примеры", ""])
    book.save(tmp_path / "Контент_раздел_Развитие.xlsx")

    path = tmp_path / "catalog.sqlite3"
    for _ in range(2):
        items = load_sources(tmp_path)
        save(path, items)
        assert {x.id for x in load(path)} == {x.id for x in items}

    role, video, article = items
    assert (role.hard, role.soft) == ("Java, SQL", "коммуникация")
    assert "раздел 1" in role.source and "разработка" in role.description
    assert video.type == "other" and "строка 4" in video.source
    assert video.description == "Видео. Запросы"
    assert article.type == "article"
    assert article.id == article.model_copy(update={"source": "строка 8"}).id

    with pytest.raises(IntegrityError):
        save(path, [role, role])
    assert len(load(path)) == 3


def test_backend_contract(tmp_path, monkeypatch):
    path = tmp_path / "catalog.sqlite3"
    save(path, demo_items())
    monkeypatch.setenv("CAREER_CATALOG_DB", str(path))
    monkeypatch.setenv("CAREER_CATALOG_STORAGE", "sqlite")
    monkeypatch.setenv("CAREER_EMBEDDINGS_PROVIDER", "local")
    monkeypatch.delenv("CAREER_CATALOG_MODEL", raising=False)
    monkeypatch.setattr(catalog_rag, "_catalog", None)

    def lookup(_):
        result = catalog_rag.search_catalog("аналитик данных", ["role"], 1)
        assert result[0]["title"] == "Стажёр Data Analyst"
        card = catalog_rag.get_catalog_item(result[0]["id"])
        assert card == result[0]
        assert card["url"] == "/catalog/" + card["id"]
        assert card["link_kind"] == "prototype"
        return card["id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert len(set(pool.map(lookup, range(16)))) == 1
    assert catalog_rag.get_catalog_item("missing") is None


def test_filters_and_empty_queries():
    catalog = Catalog(demo_items())
    assert [r["type"] for r in catalog.search_catalog("SQL", ["article"], 5)] == ["article"]
    for query, types, limit in [
        ("SQL", ["event", "vacancy"], 10), ("SQL", [], 1), ("SQL", ["role"], 0),
        ("", ["role"], 8), ("мне нравится", ["role"], 8),
        ("океанография", ["role"], 8),
    ]:
        assert catalog.search_catalog(query, types, limit) == []


def test_vectors_cannot_invent_matches():
    items = demo_items()

    class Ranker:
        def scores(self, query):
            return {item.id: float(item.type == "article") for item in items}

    catalog = Catalog(items, Ranker())
    assert catalog.search_catalog("SQL", ["role", "article"], 1)[0]["type"] == "article"
    assert catalog.search_catalog("балет", ["role"], 8) == []


def test_demo_import_respects_db_and_cli_override(tmp_path, monkeypatch):
    from catalog_rag.__main__ import main

    target = tmp_path / "demo.sqlite3"
    override = tmp_path / "override.sqlite3"
    monkeypatch.setenv("CAREER_CATALOG_DB", str(target))
    monkeypatch.setattr("sys.argv", ["catalog_rag", "--demo", "--db", str(override)])
    main()
    assert not target.exists()
    monkeypatch.setattr("sys.argv", ["catalog_rag", "--demo"])
    main()
    assert load(target) == load(override)


def test_duplicate_id_and_transliterated_query():
    items = demo_items()
    with pytest.raises(ValueError, match="ID"):
        Catalog([*items, items[0]])
    result = Catalog(items).search_catalog("Хочу разрабатывать под Андроид", ["role"], 1)
    assert result[0]["id"] == items[1].id
