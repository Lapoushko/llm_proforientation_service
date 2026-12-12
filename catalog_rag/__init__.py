"""Точка подключения backend через CAREER_CATALOG_MODULE=catalog_rag."""

import atexit
import os
from pathlib import Path
from threading import Lock

from .search import Catalog
from .storage import DEFAULT_DB, load

_catalog = None
_lock = Lock()


def _current() -> Catalog:
    global _catalog
    with _lock:
        if _catalog is None:
            storage = os.getenv("CAREER_CATALOG_STORAGE", "sqlite")
            if storage == "pangolin":
                from .pangolin import open_catalog

                _catalog = open_catalog()
                return _catalog
            if storage != "sqlite":
                raise ValueError("CAREER_CATALOG_STORAGE ожидает sqlite или pangolin")
            db = Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB))
            items = load(db)
            ranker = None
            mode = os.getenv("CAREER_EMBEDDINGS_PROVIDER", "local")
            if mode == "gigachat":
                from .embedding_index import EmbeddingRanker, index_path
                from .gigachat_embeddings import GigaChatEmbeddings

                provider = GigaChatEmbeddings()
                try:
                    ranker = EmbeddingRanker(items, provider, index_path(db))
                except Exception:
                    provider.close()
                    raise
                atexit.register(provider.close)
            elif mode != "local":
                raise ValueError("CAREER_EMBEDDINGS_PROVIDER ожидает local или gigachat")
            elif model := os.getenv("CAREER_CATALOG_MODEL"):
                from .vectors import VectorRanker

                ranker = VectorRanker(items, model)
            _catalog = Catalog(items, ranker)
        return _catalog


def search_catalog(query: str, types: list[str], limit: int) -> list[dict]:
    return _current().search_catalog(query, types, limit)


def get_catalog_item(id: str) -> dict | None:
    return _current().get_catalog_item(id)
