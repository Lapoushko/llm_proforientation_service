"""Публикация снимка в Pangolin и точный поиск по косинусному расстоянию."""

import argparse
import weakref
import json
import os
from pathlib import Path

import psycopg

from .embedding_index import EmbeddingRanker, _key, index_path
from .gigachat_embeddings import EmbeddingError, GigaChatEmbeddings
from .records import Item
from .search import Catalog
from .storage import DEFAULT_DB, load

DDL = """
CREATE TABLE IF NOT EXISTS career_rag.catalog (
    id text PRIMARY KEY,
    item jsonb NOT NULL,
    model text NOT NULL,
    revision text NOT NULL,
    embedding vector NOT NULL
)
"""
INSERT = """
INSERT INTO career_rag.catalog (id, item, model, revision, embedding)
VALUES (%s, %s::jsonb, %s, %s, %s::vector)
"""
READ = 'SELECT id, item, model, revision FROM career_rag.catalog ORDER BY id COLLATE "C"'
SCORE = """
SELECT id, 1 - (embedding <=> %s::vector)
FROM career_rag.catalog WHERE revision = %s AND model = %s
"""


def connect():
    dsn = os.getenv("CAREER_PANGOLIN_DSN")
    if not dsn:
        raise RuntimeError("Задайте CAREER_PANGOLIN_DSN")
    return psycopg.connect(dsn, connect_timeout=8, options="-c statement_timeout=15000")


def publish(items, provider, path):
    # Проверяем модель, порядок карточек и форму матрицы до начала транзакции.
    snapshot = EmbeddingRanker(items, provider, path)
    revision = _key(items, provider.model)
    with connect() as db:
        db.execute(DDL)
        db.execute("LOCK TABLE career_rag.catalog IN SHARE ROW EXCLUSIVE MODE")
        db.execute("DELETE FROM career_rag.catalog")
        with db.cursor() as cursor:
            cursor.executemany(INSERT, (
                (item.id, item.model_dump_json(), provider.model, revision,
                 json.dumps(vector.tolist(), allow_nan=False))
                for item, vector in zip(items, snapshot.matrix, strict=True)
            ))
        if db.execute("SELECT to_regclass('career_rag.kg_items')").fetchone()[0]:
            from .knowledge_db import project
            project(db, items, pg=True)


class PangolinRanker:
    def __init__(self, provider, revision, ids):
        self.provider = provider
        self.revision = revision
        self.ids = ids

    def scores(self, query):
        # Сетевой запрос к модели не удерживает соединение с БД.
        vector = json.dumps(self.provider.embed_query(query), allow_nan=False)
        with connect() as db:
            result = dict(db.execute(SCORE, (vector, self.revision, self.provider.model)))
        if result.keys() != self.ids:
            raise EmbeddingError("Каталог изменился. Перезапустите backend")
        return result


def open_catalog():
    with connect() as db:
        rows = db.execute(READ).fetchall()
    if not rows:
        raise EmbeddingError("Каталог Pangolin пуст")
    items = [Item.model_validate(row[1]) for row in rows]
    provider = GigaChatEmbeddings()
    revision = _key(items, provider.model)
    if any((key, model, version) != (item.id, provider.model, revision)
           for (key, _, model, version), item in zip(rows, items)):
        provider.close()
        raise EmbeddingError("Модель или версия каталога не совпадает")
    ranker = PangolinRanker(provider, revision, {item.id for item in items})
    weakref.finalize(ranker, provider.close)
    return Catalog(items, ranker)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", required=True, action="store_true",
                        help="Заменить каталог career_rag.catalog подготовленным снимком")
    parser.parse_args()
    db = Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB))
    items = load(db)
    provider = GigaChatEmbeddings()
    try:
        publish(items, provider, index_path(db))
        print("Опубликовано карточек", len(items))
    finally:
        provider.close()


if __name__ == "__main__":
    main()
