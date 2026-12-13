"""Синхронный клиент для пула потоков backend. Не хранит тексты запросов."""

import math
import os
import ssl
import time
from threading import Lock
from typing import Protocol
from uuid import uuid4

import httpx


class Embeddings(Protocol):
    model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, query: str) -> list[float]: ...


class EmbeddingError(RuntimeError):
    """Сбой провайдера. Сообщение не содержит текстов, токенов и тела ответа."""


class GigaChatEmbeddings:
    def __init__(self, *, transport=None):
        self.key = os.getenv("GIGACHAT_CREDENTIALS")
        if not self.key:
            raise EmbeddingError("Не задан GIGACHAT_CREDENTIALS")
        self.scope = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
        self.model = os.getenv("GIGACHAT_EMBEDDING_MODEL", "Embeddings-2")
        if self.model not in {"Embeddings", "Embeddings-2"}:
            raise EmbeddingError("Поддерживаются Embeddings и Embeddings-2")
        ca = os.getenv("GIGACHAT_CA_BUNDLE")
        self.client = httpx.Client(
            transport=transport, timeout=httpx.Timeout(25, connect=8),
            verify=ssl.create_default_context(cafile=ca) if ca else True,
        )
        self.lock = Lock()
        self.token = ""
        self.expires = 0.0

    def close(self):
        self.client.close()

    def _authorize(self, rejected=None):
        with self.lock:
            if self.token != rejected and time.time() + 30 < self.expires:
                return self.token
            response = self.client.post(
                "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
                headers={"Authorization": f"Basic {self.key}", "RqUID": str(uuid4()),
                         "Accept": "application/json"},
                data={"scope": self.scope},
            )
            response.raise_for_status()
            data = response.json()
            token = data["access_token"]
            expires = float(data["expires_at"]) / 1000
            if not isinstance(token, str) or not token or not math.isfinite(expires):
                raise EmbeddingError("Некорректный ответ OAuth")
            self.token, self.expires = token, expires
            return token

    def _batch(self, texts):
        try:
            token = self._authorize()
            for attempt in range(2):
                response = self.client.post(
                    "https://api.giga.chat/v1/embeddings",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"model": self.model, "input": texts},
                )
                if response.status_code == 401 and not attempt:
                    token = self._authorize(rejected=token)
                    continue
                response.raise_for_status()
                # Порядок ответа может отличаться от порядка входных карточек.
                rows = response.json()["data"]
                ordered = [None] * len(texts)
                for row in rows:
                    i, vector = row["index"], row["embedding"]
                    if type(i) is not int or not 0 <= i < len(texts) or ordered[i] is not None:
                        raise EmbeddingError("Некорректный индекс вектора")
                    if not isinstance(vector, list) or not any(vector) or not all(
                        type(x) in (int, float) and math.isfinite(x) for x in vector
                    ):
                        raise EmbeddingError("Некорректный вектор")
                    ordered[i] = vector
                if None in ordered:
                    raise EmbeddingError("Неполная выдача эмбеддингов")
                return ordered
        except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError):
            raise EmbeddingError("Ошибка API эмбеддингов или формата ответа") from None

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if any(not text.strip() for text in texts):
            raise ValueError("Пустой текст для векторизации")
        vectors = []
        for start in range(0, len(texts), 8):
            vectors.extend(self._batch(texts[start:start + 8]))
            if any(len(v) != len(vectors[0]) for v in vectors[-8:]):
                raise EmbeddingError("Размерность векторов изменилась")
        return vectors

    def embed_query(self, query: str) -> list[float]:
        return self.embed_documents([query])[0]
