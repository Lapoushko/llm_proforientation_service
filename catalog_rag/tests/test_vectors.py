"""Проверяем обновление кэша без загрузки весов и обращения к сети."""

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("faiss")
pytest.importorskip("sentence_transformers")

from catalog_rag.vectors import cache_key, cached_vectors


def test_cache_invalidation(tmp_path):
    folder = tmp_path / "model"
    folder.mkdir()
    config = folder / "config.json"
    config.write_text("{}")
    path = tmp_path / "vectors.npz"

    class Model:
        calls = 0

        def get_sentence_embedding_dimension(self):
            return 2

        def encode(self, texts, **kwargs):
            self.calls += 1
            return np.eye(len(texts), 2, dtype="float32")

    model = Model()

    def build(texts):
        return cached_vectors(path, cache_key(folder, texts), texts, model)

    texts = ["SQL", "Java"]
    assert np.array_equal(build(texts), build(texts))
    assert model.calls == 1
    build(texts[::-1])
    build(["SQL", "Python"])
    assert model.calls == 3
    config.write_text('{"max_length": 128}')
    build(["SQL", "Python"])
    assert model.calls == 4
