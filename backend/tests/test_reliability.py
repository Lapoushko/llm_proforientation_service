from fastapi.testclient import TestClient

from backend import main, demo
from backend.smoke_test import Model

CHAT = "/api/v1/chat"


def test_storage_failure(tmp_path, monkeypatch):
    for path in (tmp_path, tmp_path / "readonly.db"):
        monkeypatch.setenv("CAREER_ANALYTICS_DB", str(path))
        with TestClient(main.create_app(model=Model(), catalog=demo)) as client:
            ledger = client.app.state.ledger
            if ledger:
                ledger.db.execute("PRAGMA query_only=ON")
            assert client.get("/health/live").status_code == 200
            assert client.get("/health/ready").status_code == 503


def test_encrypted_restore(tmp_path, monkeypatch):
    path = tmp_path / "dialogs.db"
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(path))
    model = Model()
    with TestClient(main.create_app(model=model, catalog=demo)) as c:
        sid = c.post(CHAT, json={"message": "PRIVATE-SQL"}).json()["session_id"]
    assert sid.encode() not in path.read_bytes()
    assert b"PRIVATE-SQL" not in path.read_bytes()
    body = {"message": "Excel", "session_id": sid}
    with TestClient(main.create_app(model=model, catalog=demo)) as c:
        assert c.post(CHAT, json=body).status_code == 200
        assert model.inputs[-1]["history"][0]["user"] == "PRIVATE-SQL"
        assert c.app.state.ledger.db.execute("SELECT count(*) FROM llm_usage WHERE state='session'").fetchone()[0] == 1
    monkeypatch.setattr(main, "SESSION_TTL", 0)
    with TestClient(main.create_app(model=model, catalog=demo)) as c:
        assert c.post(CHAT, json=body).status_code == 404
