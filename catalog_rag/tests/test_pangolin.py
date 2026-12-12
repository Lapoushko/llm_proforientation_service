"""Проверяем границу PG и backend без открытия внешних соединений."""

from unittest.mock import MagicMock

import pytest

pytest.importorskip("psycopg")
pytest.importorskip("httpx")
pytest.importorskip("numpy")

from catalog_rag import pangolin as pg
from catalog_rag.fixture import demo_items


def test_catalog_snapshot(monkeypatch):
    items = sorted(demo_items(), key=lambda i: i.id)
    provider = MagicMock(model="Embeddings-2")
    provider.embed_query.return_value = [1, 0]
    revision = pg._key(items, provider.model)
    rows = [(i.id, i.model_dump(), provider.model, revision) for i in items]
    db = MagicMock()
    db.__enter__.return_value = db
    db.execute.return_value.fetchall.return_value = rows
    monkeypatch.setattr(pg, "connect", lambda: db)
    monkeypatch.setattr(pg, "GigaChatEmbeddings", lambda: provider)
    catalog = pg.open_catalog()
    db.execute.return_value = [(i.id, 1.0) for i in items]
    assert catalog.search_catalog("SQL", ["role"], 1)[0]["title"] == "Стажёр Data Analyst"
    assert catalog.search_catalog("океанография", ["role"], 1) == []
    provider.embed_query.assert_called_once_with("SQL")
    db.execute.return_value = []
    with pytest.raises(pg.EmbeddingError):
        catalog.search_catalog("SQL", ["role"], 1)


def test_missing_dsn(monkeypatch):
    monkeypatch.delenv("CAREER_PANGOLIN_DSN", raising=False)
    with pytest.raises(RuntimeError, match="CAREER_PANGOLIN_DSN"):
        pg.connect()
