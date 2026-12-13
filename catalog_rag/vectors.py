"""Локальный поиск по нормализованным эмбеддингам без передачи текстов в сеть."""

from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from zipfile import BadZipFile

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer, __version__

from .records import Item
from .storage import DEFAULT_DB


def cache_key(folder: Path, texts: list[str]) -> str:
    # Порядок строк важен. FAISS возвращает позиции, а не ID карточек.
    digest = sha256(f"v1:{__version__}:{folder.resolve()}".encode())
    for path in sorted(folder.rglob("*")):
        if path.is_file() and ".cache" not in path.parts:
            stat = path.stat()
            digest.update(f"{path.relative_to(folder)}:{stat.st_size}:{stat.st_mtime_ns}".encode())
    for text in texts:
        digest.update(sha256(text.encode()).digest())
    return digest.hexdigest()


def cached_vectors(path: Path, key: str, texts: list[str], model) -> np.ndarray:
    try:
        with np.load(path, allow_pickle=False) as data:
            if data["key"].item() == key:
                vectors = data["vectors"]
                dimension = getattr(model, "get_embedding_dimension", None)
                if dimension is None:  # Sentence Transformers 3.x и 4.x
                    dimension = model.get_sentence_embedding_dimension
                if vectors.shape == (len(texts), dimension()):
                    return vectors
    except (BadZipFile, FileNotFoundError, ValueError, KeyError, EOFError):
        pass

    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Публикуем готовый снимок одним переименованием, в том числе на Windows.
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        with tmp_path.open("wb") as stream:
            np.savez(stream, key=key, vectors=vectors)
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)
    return vectors


class VectorRanker:
    def __init__(self, items: list[Item], model_path: str):
        folder = Path(model_path)
        if not folder.is_dir():
            raise ValueError("CAREER_CATALOG_MODEL должен указывать на локальную папку модели")
        self.model = SentenceTransformer(model_path, local_files_only=True, device="cpu")
        self.lock = Lock()
        self.keys = [item.id for item in items]
        texts = [f"{i.title} {i.type} {i.description}" for i in items]
        vectors = cached_vectors(DEFAULT_DB.with_name("vectors.npz"),
                                 cache_key(folder, texts), texts, self.model)
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)

    def scores(self, query: str) -> dict[str, float]:
        # Backend читает каталог из пула потоков. Не запускаем два прохода
        # модели одновременно и отдаём приоритет последним репликам.
        with self.lock:
            vector = self.model.encode([query[-500:]], normalize_embeddings=True,
                                       show_progress_bar=False)
            scores, positions = self.index.search(vector, len(self.keys))
        return {self.keys[pos]: float(score) for pos, score in zip(positions[0], scores[0])}
