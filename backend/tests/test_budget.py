import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import budget, demo, economy
from backend.admin import BASE
from backend.analytics import Snapshot, SQLiteStorage
from backend.gigachat import GigaChat
from backend.main import create_app
from backend.metrics import Store
from backend.smoke_test import Model

CONFIG = {
    "version": 0,
    "limit": None,
    "reserve": 0,
    "thresholds": [50, 70, 85],
    "rates": [],
}
URL = BASE + "/budget"
HEAD = {"Origin": "http://testserver", "X-Puls-Admin": "budget"}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    path = tmp_path / "ledger.db"
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(path))
    monkeypatch.setenv("CAREER_ADMIN_PASSWORD", "test-secret")
    monkeypatch.setenv("CAREER_METRICS_DB", ":memory:")
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-only")
    monkeypatch.delenv("GIGACHAT_CA_BUNDLE", raising=False)
    return path


def set_price(db, price):
    db.save(
        budget.Settings(
            **{
                **CONFIG,
                "version": db.config()["version"],
                "rates": [
                    {"model": "A", "input": str(price), "output": str(price * 2)}
                ],
            }
        )
    )


def spend(db, turn):
    key, _ = db.reserve(turn, "A", "guide", "decision", [], 500)
    for _ in range(2):
        db.finish(
            key,
            {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            200,
        )


@pytest.mark.parametrize(
    "used,expected",
    [
        (0, "standard"),
        (49, "standard"),
        (50, "compact"),
        (70, "map"),
        (85, "economy"),
        (100, "local"),
        (101, "local"),
    ],
)
def test_modes(used, expected):
    assert budget.policy({**CONFIG, "limit": 100}, used) == expected
    assert budget.policy(CONFIG, used) == "standard"


def test_transactions_and_missing_usage(setup):
    db = budget.Ledger(setup)
    db.save(budget.Settings(**{**CONFIG, "limit": 100, "reserve": 30}))
    t = db.begin(Snapshot())

    def book(_):
        try:
            return db.reserve(t, "A", "explore", "decision", [], 100)
        except budget.Blocked:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        booked = [x for x in pool.map(book, range(8)) if x]
    assert len(booked) == 1 and db.used(t.sid) == 70
    db.finish(booked[0][0], None, 200)
    assert db.used(t.sid) == 70
    ticket, _ = db.reserve(t, "A", "guide", "review", [], 100)
    assert db.used(t.sid) == 100
    with pytest.raises(budget.Blocked):
        db.reserve(t, "A", "guide", "review", [], 100)
    db.finish(ticket, {"prompt_tokens": 9, "completion_tokens": 1}, 200)
    assert db.used(t.sid) == 80
    assert db.used(db.begin(Snapshot()).sid) == 0
    db.db.close()


def test_ot05_and_migration(setup):
    storage = SQLiteStorage(setup)
    storage.save(Snapshot(assistant_messages=1))
    db = budget.Ledger(setup)
    set_price(db, 2)
    a = Snapshot(assistant_messages=2)
    turn = db.begin(a)
    spend(db, turn)
    a.first_map_at = time.time()
    storage.save(a)
    time.sleep(0.005)
    set_price(db, 3)
    spend(db, turn)
    b = Snapshot(
        started=time.time() - 8000, last_active=time.time() - 4000, assistant_messages=1
    )
    storage.save(b)
    spend(db, db.begin(b))
    store = Store()
    report = economy.compute(db, store, 0, 4102444800, 3600)
    assert report["period"]["tokens"] == 450
    assert report["period"]["cost"] == 1.6
    assert report["avg_session"] == 0.8 and report["avg_tokens"] == 225
    assert (
        report["direct"] == 0.4
        and report["after_map"] == 0.6
        and report["incomplete"] == 0.6
        and report["full"] == 1.6
    )
    assert report["sessions"] == 2 and report["maps"] == 1
    assert db.db.execute("SELECT COUNT(*) FROM dialogs").fetchone()[0] == 3
    assert db.db.execute("SELECT COUNT(*) FROM model_pricing").fetchone()[0] == 2
    db.db.close()
    store.db.close()


def test_admin_writes(setup):
    with TestClient(create_app(model=Model(), catalog=demo)) as c:
        assert c.get(URL).status_code == 401
        assert c.put(URL, json=CONFIG, headers=HEAD).status_code == 401
        c.post(BASE + "/session", data={"password": "test-secret"})
        assert c.get(URL).json()["config"] == CONFIG
        for headers in [
            {},
            {**HEAD, "Origin": "http://foreign.invalid"},
            {**HEAD, "Sec-Fetch-Site": "cross-site"},
        ]:
            assert c.put(URL, json=CONFIG, headers=headers).status_code == 403
        for bad in [
            {"limit": -1},
            {"reserve": 1},
            {"thresholds": [1, 1, 100]},
            {"rates": [{"model": "A", "input": "-1", "output": "3"}]},
            {"limit": True},
        ]:
            assert c.put(URL, json={**CONFIG, **bad}, headers=HEAD).status_code == 400
        assert c.put(URL, json={**CONFIG, "limit": 0}, headers=HEAD).status_code == 200
        assert c.put(URL, json=CONFIG, headers=HEAD).status_code == 409
    with TestClient(create_app(model=Model(), catalog=demo)) as c:
        assert c.app.state.ledger.config()["limit"] == 0


def test_retries_review_live_limit_and_profile(setup):
    calls = []

    def respond(request):
        if request.url.path.endswith("oauth"):
            return httpx.Response(
                200, json={"access_token": "fake", "expires_at": 4102444800000}
            )
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(401)
        content = [
            "bad-json",
            '{"status":"clarify","message":"Что вам понравилось в SQL?","hypotheses":[]}',
            '{"allow":true}',
        ][len(calls) - 2]
        return httpx.Response(
            200,
            json={
                "usage": {
                    "prompt_tokens": 12,
                    "completion_tokens": 8,
                    "total_tokens": 20,
                },
                "choices": [{"message": {"content": content}}],
            },
        )

    model = GigaChat()
    asyncio.run(model.close())
    model.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with TestClient(create_app(model=model, catalog=demo)) as c:
        chat = "/api/v1/chat"
        response = c.post(chat, json={"message": "SQL Excel"})
        sid = response.json()["session_id"]
        db = c.app.state.ledger
        rows = db.db.execute(
            "SELECT kind,total FROM llm_usage WHERE state='done' ORDER BY rowid"
        ).fetchall()
        assert [tuple(r) for r in rows] == [
            ("decision", 0),
            ("decision", 20),
            ("decision", 20),
            ("review", 20),
        ]
        db.save(budget.Settings(**{**CONFIG, "limit": 60}))
        for text in [
            "Привет",
            "Начать сначала",
            "Я передумал, хочу в дизайн",
            "Хочу работать с SQL",
        ]:
            assert (
                c.post(chat, json={"message": text, "session_id": sid}).status_code
                == 200
            )
        assert len(calls) == 4
        totals = economy.compute(db, c.app.state.metrics, 0, 4102444800, 3600)
        assert totals["period"]["tokens"] == 60 and totals["period"]["cost"] is None
        assert totals["limited"] == 1 and totals["sessions"] == 1
        assert (
            db.db.execute(
                "SELECT COUNT(*) FROM llm_usage WHERE sid=?", (sid,)
            ).fetchone()[0]
            == 0
        )
    asyncio.run(model.close())


def test_call_time_versus_cohort_and_legacy(setup):
    from backend.metrics import hour

    h = hour()
    start = (h - 1) * 3600
    store = Store()
    store.add({(h - 1, "llm.decision.total_tokens"): 75})
    db = budget.Ledger(setup)
    set_price(db, 1)
    row = Snapshot(
        started=start + 10, assistant_messages=1, first_map_at=time.time() + 1
    )
    SQLiteStorage(setup).save(row)
    spend(db, db.begin(row))
    before = economy.compute(db, store, start, start + 3600, 3600)
    assert before["period"]["tokens"] == 0
    assert before["historic"][start]["tokens"] == 75
    assert before["avg_tokens"] == 150 and before["full"] == 0.2
    after = economy.compute(db, store, start + 3600, start + 7200, 3600)
    assert after["period"]["tokens"] == 150 and after["sessions"] == 0
    assert after["full"] is None
    store.db.close()
    db.db.close()


def test_price_locked_when_in_flight(setup):
    db = budget.Ledger(setup)
    set_price(db, 1)
    turn = db.begin(Snapshot())
    ticket, _ = db.reserve(turn, "A", "guide", "decision", [], 520)
    set_price(db, 2)
    db.finish(
        ticket,
        {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        200,
    )
    assert (
        float(
            db.db.execute(
                "SELECT cost FROM llm_usage WHERE id=?", (ticket,)
            ).fetchone()[0]
        )
        == 0.2
    )
    db.db.close()


def test_api_budget_cannot_be_bypassed_by_review(setup):
    calls = []

    def respond(request):
        if request.url.path.endswith("oauth"):
            return httpx.Response(
                200, json={"access_token": "fake", "expires_at": 4102444800000}
            )
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "usage": {
                    "prompt_tokens": 99500,
                    "completion_tokens": 500,
                    "total_tokens": 100000,
                },
                "choices": [
                    {
                        "message": {
                            "content": '{"status":"clarify","message":"Непроверенный ответ?","hypotheses":[]}'
                        }
                    }
                ],
            },
        )

    model = GigaChat()
    asyncio.run(model.close())
    model.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with TestClient(create_app(model=model, catalog=demo)) as c:
        db = c.app.state.ledger
        db.save(budget.Settings(**{**CONFIG, "limit": 100000}))
        r = c.post("/api/v1/chat", json={"message": "SQL Excel"})
        assert len(calls) == 1 and r.status_code == 200
        assert "Непроверенный" not in r.text
        assert (
            db.db.execute(
                "SELECT COUNT(*) FROM llm_usage WHERE state='blocked'"
            ).fetchone()[0]
            == 1
        )
    asyncio.run(model.close())


def test_zero_or_insufficient_budget_never_calls_provider(setup):
    def forbidden(request):
        raise AssertionError("Unexpected external request")

    model = GigaChat()
    asyncio.run(model.close())
    model.client = httpx.AsyncClient(transport=httpx.MockTransport(forbidden))
    with TestClient(create_app(model=model, catalog=demo)) as c:
        db = c.app.state.ledger
        for version, limit in enumerate([0, 1]):
            db.save(budget.Settings(**{**CONFIG, "limit": limit, "version": version}))
            assert (
                c.post("/api/v1/chat", json={"message": "SQL Excel"}).status_code == 200
            )
        assert (
            db.db.execute(
                "SELECT COUNT(*) FROM llm_usage WHERE state='blocked'"
            ).fetchone()[0]
            == 2
        )
    asyncio.run(model.close())


def test_unsent_and_interrupted_requests(setup):
    db = budget.Ledger(setup)
    turn = db.begin(Snapshot())
    token = budget.current.set(turn)
    try:
        for sent in (False, True):
            with (
                pytest.raises(asyncio.CancelledError),
                budget.attempt("A", "guide", "decision", [], 100) as info,
            ):
                info["sent"] = sent
                raise asyncio.CancelledError
            assert db.used(turn.sid) == (102 if sent else 0)
    finally:
        budget.current.reset(token)
        db.db.close()
