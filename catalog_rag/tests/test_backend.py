"""Проверка действующего API с локальным каталогом и заменой внешней модели."""

import pytest

import catalog_rag
from catalog_rag.fixture import demo_items
from catalog_rag.storage import save

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from backend.main import create_app
from backend.smoke_test import Model, proposal
from fastapi.testclient import TestClient


def test_chat_resolves_only_retrieved_items(tmp_path, monkeypatch):
    db = tmp_path / "demo.sqlite3"
    roles_and_steps = demo_items()
    save(db, roles_and_steps)
    monkeypatch.setenv("CAREER_CATALOG_MODULE", "catalog_rag")
    monkeypatch.setenv("CAREER_CATALOG_DB", str(db))
    monkeypatch.setenv("CAREER_CATALOG_STORAGE", "sqlite")
    monkeypatch.setenv("CAREER_EMBEDDINGS_PROVIDER", "local")
    monkeypatch.delenv("CAREER_CATALOG_MODEL", raising=False)
    monkeypatch.setattr(catalog_rag, "_catalog", None)

    analyst, android, sql, kotlin = roles_and_steps
    model = Model()
    model.decision = {
        "status": "ready", "message": "",
        "hypotheses": [proposal(analyst.id, sql.id), proposal(android.id, kotlin.id)],
    }
    with TestClient(create_app(model=model)) as client:
        request = {"message": "Дай карту SQL Python Kotlin Android"}
        response = client.post("/api/v1/chat", json=request).json()
        assert response["status"] == "ready"
        assert len(response["hypotheses"]) == 2
        assert client.get("/api/v1/catalog/" + sql.id).json() == sql.card()
        assert client.get("/api/v1/catalog/missing").status_code == 404

        # Карточки Android и Kotlin существуют, но не попадут в выдачу по SQL.
        narrow = client.post("/api/v1/chat", json={"message": "Дай карту SQL"}).json()
        assert narrow["status"] == "clarify"
