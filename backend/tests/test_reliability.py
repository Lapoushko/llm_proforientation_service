from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient
from starlette.concurrency import run_in_threadpool

from backend import main, demo
from backend.smoke_test import Model

CHAT = "/api/v1/chat"


def test_chat_overload_rejects_excess_and_recovers(monkeypatch):
    monkeypatch.setenv("CAREER_MAX_TURNS", "1")
    monkeypatch.setenv("CAREER_MAX_PENDING_CHAT", "0")
    started, release = Event(), Event()

    class SlowModel(Model):
        async def complete(self, system, data):
            started.set()
            await run_in_threadpool(release.wait, 5)
            return await super().complete(system, data)

    model = SlowModel()
    with TestClient(main.create_app(model=model, catalog=demo)) as client, ThreadPoolExecutor() as pool:
        body = {"message": "Люблю SQL"}
        first = pool.submit(client.post, CHAT, json=body)
        try:
            assert started.wait(3)
            blocked = client.post(CHAT, json=body)
            assert blocked.status_code == 503
            assert blocked.headers["Retry-After"] == "5"
            assert blocked.json()["error"]["code"] == "provider_unavailable"
            assert not model.inputs
            assert client.get("/health/live").status_code == 200
        finally:
            release.set()
        assert first.result(timeout=5).status_code == 200
        assert client.post(CHAT, json=body).status_code == 200
        assert len(model.inputs) == 2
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


def test_independent_report_reader(tmp_path):
    ledger = main.budget.Ledger(tmp_path / "report.db")
    with ledger.reader() as reader:
        assert reader is not ledger.db
        assert reader.execute("SELECT COUNT(*) FROM llm_usage").fetchone()[0] == 0
        ledger.begin(main.Snapshot())
        assert reader.execute("SELECT COUNT(*) FROM llm_usage").fetchone()[0] == 0
    ledger.db.close()


def test_short_deadline_uses_local(monkeypatch):
    monkeypatch.setattr(main, "TURN_TIMEOUT", 3)
    with TestClient(main.create_app(catalog=demo)) as c:
        response = c.post(CHAT, json={"message": "SQL"})
        assert response.status_code == 200
        assert c.app.state.ledger.db.execute("SELECT COUNT(*) FROM llm_usage WHERE state!='session'").fetchone()[0] == 0


def test_estimate_uses_comparable_model_only():
    ledger = main.budget.Ledger(":memory:")
    turn = ledger.begin(main.Snapshot())
    for _ in range(32):
        key, _ = ledger.reserve(turn, "A", "guide", "decision", ["x" * 996], 100)
        ledger.finish(key, {"prompt_tokens": 220, "completion_tokens": 5}, 200)
    assert ledger.estimate("A", "guide", "decision", 1000) == 500
    assert ledger.estimate("B", "guide", "decision", 1000) == 1000
    assert ledger.estimate("A", "guide", "review", 1000) == 1000
    ledger.db.close()


def test_map_review_keeps_share_of_reserve():
    db = main.budget.Ledger(":memory:")
    db.save(main.budget.Settings(**{**db.config(), "limit": 100, "reserve": 60}))
    turn = db.begin(main.Snapshot())
    for phase, kind, expected in [("guide", "decision", 40), ("map", "decision", 80),
                                  ("guide", "review", 100)]:
        db.reserve(turn, "A", phase, kind, [], 100)
        assert db.used(turn.sid) == expected
    db.db.close()


def test_reconcile_once():
    ledger = main.budget.Ledger(":memory:")
    turn = ledger.begin(main.Snapshot())
    ticket, _ = ledger.reserve(turn, "A", "guide", "decision", [], 100)
    assert not ledger.reconcile(ticket, 2, 1)
    ledger.finish(ticket, None, 504)
    assert ledger.used(turn.sid) == 102
    assert ledger.reconcile(ticket, 2, 1)
    assert not ledger.reconcile(ticket, 0, 0)
    assert ledger.used(turn.sid) == 3
    ledger.db.close()


def test_session_definitions(tmp_path):
    from backend.economy import compute
    db = main.budget.Ledger(tmp_path / "c.db")
    store = main.SQLiteStorage(db.path)
    for count in (0, 1):
        row = main.Snapshot(assistant_messages=count, status="clarify" if count else "timeout")
        db.begin(row)
        store.save(row)
    metrics = main.metrics.Store()
    counts = compute(db, metrics, 0, 2100000000, 3600)["cohort_counts"]
    assert counts["started"] == 2 and counts["answered"] == counts["failed_last_turn"] == 1
    db.db.close()
    metrics.db.close()


def test_retry_on_shutdown():
    class Intermittent:
        calls = 0
        saved = None

        def save(self, row):
            self.calls += 1
            if self.calls <= 3:
                raise OSError
            self.saved = row

    store = Intermittent()
    with TestClient(main.create_app(model=Model(), catalog=demo, analytics=store)) as c:
        assert c.post(CHAT, json={"message": "SQL"}).status_code == 200
    assert store.calls == 4 and store.saved.assistant_messages == 1


def test_concurrent_dialogs(tmp_path, monkeypatch):
    from time import perf_counter
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(tmp_path / "load.db"))
    monkeypatch.setenv("CAREER_MAX_TURNS", "1")
    monkeypatch.setenv("CAREER_MAX_PENDING_CHAT", "11")
    with TestClient(main.create_app(model=Model(), catalog=demo)) as c:
        def chat(index):
            start = perf_counter()
            body = {"message": "SQL"}
            for _ in range(2):
                response = c.post(CHAT, json=body)
                assert response.status_code == 200
                body["session_id"] = response.json()["session_id"]
            return body["session_id"], perf_counter() - start

        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(chat, range(48)))
        assert len({sid for sid, _ in results}) == 48
        with c.app.state.ledger.reader() as db:
            assert db.execute("SELECT COUNT(*) FROM dialogs WHERE assistant_messages=2").fetchone()[0] == 48
        print("96 requests, p95 seconds per pair", sorted(t for _, t in results)[45])


def test_capacity_restores_evicted_dialog(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(tmp_path / "cap.db"))
    monkeypatch.setenv("CAREER_SESSION_LIMIT", "1")
    model = Model()
    with TestClient(main.create_app(model=model, catalog=demo)) as c:
        sid = c.post(CHAT, json={"message": "SQL"}).json()["session_id"]
        assert c.post(CHAT, json={"message": "Java"}).status_code == 200
        assert c.post(CHAT, json={"session_id": sid, "message": "Excel"}).status_code == 200
        assert model.inputs[-1]["history"][0]["user"] == "SQL"


def test_persistent_admin(tmp_path, monkeypatch):
    from backend.admin import BASE, COOKIE
    monkeypatch.setenv("CAREER_ADMIN_PASSWORD", "test")
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(tmp_path / "admin.db"))
    with TestClient(main.create_app(model=Model())) as c:
        c.post(BASE + "/session", data={"password": "test"})
        token = c.cookies[COOKIE]
    with TestClient(main.create_app(model=Model())) as c:
        c.cookies.set(COOKIE, token)
        assert c.get(BASE + "/budget").status_code == 200
        c.post(BASE + "/session", data={"logout": "1"})
        assert c.get(BASE + "/budget").status_code == 401


def test_archive_rollover(monkeypatch):
    from backend.admin import usage
    clock = [24019]
    monkeypatch.setattr(main.metrics, "hour", lambda: clock[0])
    store = main.metrics.Store()
    key = "llm.decision.requests"
    store.add({(24019, key): 3, (24020, key): 2})
    for delta in (720, 721, 722):
        clock[0] = 24019 + delta
        store.add({(clock[0], key): 1})
        assert usage(store, 24019 * 3600, 24043 * 3600)["decisions"] == 5
    assert store.db.execute("SELECT COUNT(*) FROM daily_counts").fetchone()[0] == 1
    store.db.close()
