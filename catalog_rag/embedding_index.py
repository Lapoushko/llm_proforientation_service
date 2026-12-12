"""Локальный снимок для проверки эмбеддингов до подключения Pangolin."""

import argparse
import os
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from .gigachat_embeddings import EmbeddingError, Embeddings, GigaChatEmbeddings
from .storage import DEFAULT_DB, load


def index_path(db: Path) -> Path:
    return db.with_name(db.name + ".gigachat.npz")


def _texts(items):
    return [f"{i.title} {i.type} {i.description}" for i in items]


def _key(items, model):
    digest = sha256(model.encode())
    for item, text in zip(items, _texts(items)):
        digest.update(sha256((item.id + text).encode()).digest())
    return digest.hexdigest()


def _normalize(vectors):
    matrix = np.asarray(vectors, dtype=np.float64)
    if matrix.ndim != 2 or not matrix.size:
        raise EmbeddingError("Некорректная форма матрицы")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms == 0).any():
        raise EmbeddingError("Некорректная длина вектора")
    return matrix / norms


def build(items, provider: Embeddings, path: Path):
    key = _key(items, provider.model)
    if path.exists():
        with np.load(path, allow_pickle=False) as data:
            if data["key"].item() == key:
                return False
    vectors = _normalize(provider.embed_documents(_texts(items)))
    if len(vectors) != len(items):
        raise EmbeddingError("Число векторов не совпало с каталогом")
    # Старый снимок остаётся доступен до успешной записи нового.
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(tmp.name)
    try:
        with tmp:
            np.savez(tmp, key=key, vectors=vectors)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return True


class EmbeddingRanker:
    def __init__(self, items, provider: Embeddings, path: Path):
        self.provider = provider
        self.ids = [i.id for i in items]
        if not path.exists():
            raise EmbeddingError("Подготовьте индекс через python -m catalog_rag.embedding_index --build")
        with np.load(path, allow_pickle=False) as data:
            if data["key"].item() != _key(items, provider.model):
                raise EmbeddingError("Каталог или модель изменились. Обновите индекс")
            self.matrix = _normalize(data["vectors"])
        if len(self.matrix) != len(self.ids):
            raise EmbeddingError("Неполный индекс")

    def scores(self, query: str) -> dict[str, float]:
        vector = _normalize([self.provider.embed_query(query)])[0]
        if self.matrix.shape[1] != len(vector):
            raise EmbeddingError("Размерность запроса не совпала с индексом")
        return dict(zip(self.ids, (self.matrix @ vector).tolist()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", required=True,
                        help="Отправить тексты карточек в GigaChat для построения индекса")
    parser.parse_args()
    db = Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB))
    items = load(db)
    provider = GigaChatEmbeddings()
    try:
        changed = build(items, provider, index_path(db))
        print("Индекс обновлён" if changed else "Индекс актуален", len(items), provider.model)
    finally:
        provider.close()


if __name__ == "__main__":
    main()
