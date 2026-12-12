"""Проверка HTTP-контракта и индекса без реальных ключей и сетевых запросов."""

import json
import time

import pytest

httpx = pytest.importorskip("httpx")
pytest.importorskip("numpy")

from catalog_rag.embedding_index import EmbeddingRanker, build
from catalog_rag.fixture import demo_items
from catalog_rag.gigachat_embeddings import EmbeddingError, GigaChatEmbeddings


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "fake")
    monkeypatch.setenv("GIGACHAT_EMBEDDING_MODEL", "Embeddings-2")
    monkeypatch.delenv("GIGACHAT_CA_BUNDLE", raising=False)
    calls = []

    def respond(request):
        calls.append(request)
        if request.url.path.endswith("/oauth"):
            assert request.headers["Authorization"] == "Basic fake"
            return httpx.Response(200, json={"access_token": str(len(calls)),
                                             "expires_at": (time.time() + 900) * 1000})
        assert request.url.path == "/v1/embeddings"
        if request.headers["Authorization"] == "Bearer 1":
            return httpx.Response(401)
        payload = json.loads(request.content)
        assert payload["model"] == "Embeddings-2"
        rows = [{"index": i, "embedding": [i + 1, 1]} for i, _ in enumerate(payload["input"])]
        return httpx.Response(200, json={"data": rows[::-1]})

    provider = GigaChatEmbeddings(transport=httpx.MockTransport(respond))
    try:
        yield provider, calls
    finally:
        provider.close()


def test_batch_order_and_auth_refresh(client):
    provider, calls = client
    result = provider.embed_documents(["SQL"] * 9)
    assert result == [[i + 1, 1] for i in range(8)] + [[1, 1]]
    assert len(calls) == 5  # OAuth, 401, OAuth, пакет из восьми, последний текст
    assert calls[-1].headers["Authorization"] == "Bearer 3"


def test_index_reuse_and_stale_catalog(tmp_path, client):
    provider, calls = client
    items = demo_items()
    path = tmp_path / "demo.npz"
    assert build(items, provider, path)
    count = len(calls)
    assert not build(items, provider, path)
    assert len(calls) == count
    ranker = EmbeddingRanker(items, provider, path)
    assert ranker.scores("SQL")[items[0].id] == pytest.approx(1)
    with pytest.raises(EmbeddingError):
        EmbeddingRanker(items[::-1], provider, path)
    provider.model = "Embeddings"
    with pytest.raises(EmbeddingError):
        EmbeddingRanker(items, provider, path)


@pytest.mark.parametrize("rows", [[], [(0, [1]), (0, [2])], [(0, [0])], [(2, [1])]])
def test_reject_invalid_responses(client, monkeypatch, rows):
    provider, _ = client
    monkeypatch.setattr(provider, "_authorize", lambda: "fake")
    response = httpx.Response(200, request=httpx.Request("POST", "https://example.org"),
                              json={"data": [{"index": i, "embedding": v} for i, v in rows]})
    monkeypatch.setattr(provider.client, "post", lambda *args, **kwargs: response)
    with pytest.raises(EmbeddingError):
        provider.embed_query("SQL")
