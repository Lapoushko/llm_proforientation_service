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
