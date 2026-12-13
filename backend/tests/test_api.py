import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import demo, main
from backend.smoke_test import Model, smoke

CHAT = "/api/v1/chat"


def test_dialog_scenarios():
    smoke()


def test_readiness_without_external_calls(monkeypatch):
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "")
    monkeypatch.delenv("GIGACHAT_CA_BUNDLE", raising=False)
    monkeypatch.setenv("CAREER_REQUIRE_CHAT", "0")
    with TestClient(main.create_app(catalog=demo)) as client:
        path = "/health/ready"
        assert client.get(path).json() == {"catalog": "verified", "chat_configured": False}
        monkeypatch.setenv("CAREER_REQUIRE_CHAT", "1")
        assert client.get(path).status_code == 503
        monkeypatch.setenv("CAREER_REQUIRE_CHAT", "0")
        monkeypatch.setattr(demo, "get_catalog_item", lambda key: None)
        assert client.get(path).status_code == 503


@pytest.fixture
def api_logs(caplog, monkeypatch):
    monkeypatch.setenv("CAREER_LOG_LEVEL", "INFO")
    monkeypatch.setattr(main.observability.logger, "handlers", [caplog.handler])
    return caplog


def rows(logs):
    return [json.loads(r.getMessage()) for r in logs.records if r.name == "puls.api"]


def test_safe_turn_logging(api_logs):
    caplog = api_logs
    model = Model()
    with TestClient(main.create_app(model=model, catalog=demo)) as client:
        sid = client.post(CHAT, json={"message": "PRIVATE-SQL"}).json()["session_id"]
        model.fail = True
        client.post(CHAT, json={"message": "PRIVATE-VBA", "session_id": sid})
    assert any(r.get("failure") == "unavailable" for r in rows(caplog))
    assert any("duration_ms" in r for r in rows(caplog))
    assert "PRIVATE" not in caplog.text and sid not in caplog.text


def test_catalog_mismatch_is_not_a_success(monkeypatch):
    monkeypatch.setattr(demo, "get_catalog_item", lambda key: demo.ITEMS["item-2"])
    with TestClient(main.create_app(model=Model(), catalog=demo)) as client:
        result = client.get("/api/v1/catalog/item-1")
        assert result.status_code == 503
        assert result.json()["error"]["code"] == "provider_unavailable"
        assert "item-2" not in result.text


def test_log_request_id_and_redaction(api_logs):
    with TestClient(main.create_app(model=Model(), catalog=demo)) as client:
        result = client.get("/api/v1/catalog/PRIVATE-ID?key=PRIVATE-QUERY", headers={
            "X-Request-ID": "PRIVATE-ID", "Authorization": "Bearer PRIVATE-TOKEN",
            "X-Metrics-Key": "PRIVATE-KEY", "Cookie": "secret=PRIVATE",
        })
        chat = client.post(CHAT, json={"message": "PRIVATE-SQL"})
        unknown = client.get("/PRIVATE")
        client.get("/health/ready")
    requests = [r for r in rows(api_logs) if r["event"] == "http.request"]
    assert [r["route"] for r in requests] == ["/api/v1/catalog/{item_id}", CHAT, "unmatched"]
    assert [r["status"] for r in requests] == [404, 200, 404]
    ids = [r.headers["x-request-id"] for r in (result, chat, unknown)]
    assert len(set(ids)) == 3 and ids == [r["request_id"] for r in requests]
    assert any(r["event"] == "chat.turn" and r["request_id"] == ids[1] for r in rows(api_logs))
    assert "PRIVATE" not in api_logs.text


def test_unexpected_error_is_safe(api_logs):
    app = main.create_app(model=Model(), catalog=demo)

    @app.get("/fail")
    async def fail():
        raise ValueError("PRIVATE-TOKEN")

    with TestClient(app) as client:
        result = client.get("/fail")
    assert result.status_code == 500
    assert "PRIVATE" not in api_logs.text + result.text
    errors = [r for r in rows(api_logs) if r["level"] == "ERROR"]
    assert errors[0]["error_type"] == "ValueError"
    assert all(r["request_id"] == result.headers["x-request-id"] for r in errors)


def test_parallel_request_ids(api_logs):
    asyncio.run(parallel_requests(api_logs))


async def parallel_requests(api_logs):
    app = main.create_app(model=Model(), catalog=demo)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            responses = await asyncio.gather(*(c.post(CHAT, json={"message": "SQL"}) for _ in range(5)))
    ids = {r.headers["x-request-id"] for r in responses}
    assert len(ids) == 5
    assert {r["request_id"] for r in rows(api_logs) if r["event"] == "chat.turn"} == ids


@pytest.mark.parametrize("body", [
    {"message": " "},
    {"message": "x" * 4001},
    {"message": "SQL", "profile": {"admin": True}},
    {"message": "SQL", "demo_profile_id": "partial-data-profile"},
])
def test_invalid_request_never_reaches_model(body):
    model = Model()
    with TestClient(main.create_app(model=model, catalog=demo, demo_enabled=False)) as client:
        response = client.post(CHAT, json=body)
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_request"
        assert not model.inputs


def test_capacity_recovers_after_session_expiry(monkeypatch):
    # Without durable storage we must never evict a live conversation.
    monkeypatch.setenv("CAREER_ANALYTICS_DB", ":memory:")
    monkeypatch.setattr(main, "SESSION_LIMIT", 1)
    model = Model()
    with TestClient(main.create_app(model=model, catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "SQL"}).json()
        assert client.post(CHAT, json={"message": "Python"}).status_code == 503
        monkeypatch.setattr(main, "SESSION_TTL", 0)
        expired = client.post(CHAT, json={"message": "SQL", "session_id": first["session_id"]})
        assert expired.status_code == 404
        assert expired.json()["error"]["code"] == "session_not_found"
        assert client.post(CHAT, json={"message": "Python"}).status_code == 200


def test_failed_first_turn_releases_session(monkeypatch):
    monkeypatch.setattr(main, "SESSION_LIMIT", 1)
    model = Model()
    model.fail = True
    with TestClient(main.create_app(model=model, catalog=demo)) as client:
        assert client.post(CHAT, json={"message": "SQL"}).status_code == 503
        model.fail = False
        assert client.post(CHAT, json={"message": "Python"}).status_code == 200
        assert model.inputs[-1]["history"] == []


def test_cancelled_first_turn_releases_capacity(monkeypatch):
    monkeypatch.setattr(main, "SESSION_LIMIT", 1)

    async def run():
        started = asyncio.Event()

        class WaitingModel(Model):
            async def complete(self, system, data):
                started.set()
                await asyncio.Event().wait()

        app = main.create_app(model=WaitingModel(), catalog=demo)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
                task = asyncio.create_task(c.post(CHAT, json={"message": "SQL"}))
                await asyncio.wait_for(started.wait(), 2)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                app.state.model = Model()
                assert (await c.post(CHAT, json={"message": "SQL"})).status_code == 200

    asyncio.run(run())


def test_whole_turn_deadline_includes_review_and_preserves_history(monkeypatch):
    class SlowReview(Model):
        slow = False

        async def complete(self, system, data):
            if self.slow:
                await asyncio.sleep(0.08)
            return await super().complete(system, data)

    model = SlowReview()
    with TestClient(main.create_app(model=model, catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "SQL"}).json()
        payload = {"session_id": first["session_id"], "message": "Excel"}
        model.decision["message"] = "Что вы делали в Excel?"
        monkeypatch.setattr(main, "TURN_TIMEOUT", 0.12)
        model.slow = True
        assert client.post(CHAT, json=payload).status_code == 503
        model.slow = False
        monkeypatch.setattr(main, "TURN_TIMEOUT", 25)
        assert client.post(CHAT, json=payload).status_code == 200
        assert [h["user"] for h in model.inputs[-1]["history"]] == ["SQL"]


def test_queue_wait_counts_towards_deadline(monkeypatch):
    monkeypatch.setattr(main, "MAX_ACTIVE_TURNS", 0)
    monkeypatch.setattr(main, "TURN_TIMEOUT", 0.02)
    model = Model()
    with TestClient(main.create_app(model=model, catalog=demo)) as client:
        assert client.post(CHAT, json={"message": "SQL"}).status_code == 503
        assert not model.inputs
