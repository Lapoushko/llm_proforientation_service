"""Точка подключения backend через CAREER_CATALOG_MODULE=catalog_rag."""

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
            items = load(Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB)))
            ranker = None
            if model := os.getenv("CAREER_CATALOG_MODEL"):
                from .vectors import VectorRanker

                ranker = VectorRanker(items, model)
            _catalog = Catalog(items, ranker)
        return _catalog


def search_catalog(query: str, types: list[str], limit: int) -> list[dict]:
    return _current().search_catalog(query, types, limit)


def get_catalog_item(id: str) -> dict | None:
    return _current().get_catalog_item(id)
