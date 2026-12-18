"""Точка подключения backend через CAREER_CATALOG_MODULE=catalog_rag."""

import weakref
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

from .search import Catalog
from .storage import DEFAULT_DB, load

_catalog = None
_lock = Lock()
_revision = None


def _version():
    if os.getenv("CAREER_CATALOG_STORAGE", "sqlite") == "pangolin":
        from .pangolin import connect
        with connect() as db:
            return ("pangolin", db.execute("SELECT revision FROM career_rag.catalog LIMIT 1").fetchone())
    db = Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB))
    stat = db.stat()
    return str(db), stat.st_ino, stat.st_size, stat.st_mtime_ns


def snapshot():
    """Pin a coherent catalog for search, validation and map lookup within one turn."""
    return _current()


def _current() -> Catalog:
    global _catalog, _revision
    with _lock:
        version = _version()
        if _catalog is None or version != _revision:
            storage = os.getenv("CAREER_CATALOG_STORAGE", "sqlite")
            if storage == "pangolin":
                from .pangolin import open_catalog

                _catalog = open_catalog()
                _catalog.catalog_version = uuid4().hex
                _revision = version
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
                weakref.finalize(ranker, provider.close)
            elif mode != "local":
                raise ValueError("CAREER_EMBEDDINGS_PROVIDER ожидает local или gigachat")
            elif model := os.getenv("CAREER_CATALOG_MODEL"):
                from .vectors import VectorRanker

                ranker = VectorRanker(items, model)
            _catalog = Catalog(items, ranker)
            _catalog.catalog_version = uuid4().hex
            _revision = version
        return _catalog


def search_catalog(query: str, types: list[str], limit: int) -> list[dict]:
    return snapshot().search_catalog(query, types, limit)


def get_catalog_item(id: str) -> dict | None:
    return _current().get_catalog_item(id)


def learning_routes(catalog, roles, profile, query):
    from .learning import routes
    return routes(catalog, roles, profile, query)


def knowledge_service(adapters=None):
    """Use one pinned catalog across knowledge lookups."""
    from .knowledge import Knowledge
    if adapters is None:
        from .programs import LocalPrograms
        from .education import Resources
        adapters = (Resources("stepik"), Resources("openedu"), Resources("leti"), LocalPrograms(), LocalPrograms("universities"))
    return Knowledge(snapshot(), adapters)


def public_directory(role_id):
    from .external import directory
    role = snapshot().items.get(role_id)
    return directory(role) if role and role.type == "role" else None


def public_programs(role_id, university, query, offset):
    from .universities import browse
    role = snapshot().items.get(role_id)
    return browse(role, university, query, offset) if role and role.type == "role" else None
