import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.admin import BASE, COOKIE, ZONE
from backend.analytics import SQLiteStorage, Snapshot
from backend.smoke_test import Model, create_app, demo

PASSWORD = "local-fixture-only"
DAY = datetime.now(ZONE).date()
DATA = BASE + "/data"


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("CAREER_ADMIN_PASSWORD", PASSWORD)
    monkeypatch.delenv("CAREER_ADMIN_SECURE", raising=False)
    monkeypatch.setenv("CAREER_METRICS_DB", ":memory:")
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(tmp_path / "test.sqlite3"))
    return SQLiteStorage()


def login(client):
    result = client.post(BASE + "/session", data={"password": PASSWORD}, follow_redirects=False)
    assert result.status_code == 303
    assert "HttpOnly" in result.headers["set-cookie"] and "SameSite=strict" in result.headers["set-cookie"]
    assert COOKIE in client.cookies


def get(client, start=DAY, end=DAY):
    return client.get(DATA, params={"start": str(start), "end": str(end)})


def test_access(env, monkeypatch):
    with TestClient(create_app(model=Model())) as c:
        assert "password" in c.get(BASE).text
        assert c.get(BASE + "/assets/dashboard.js").status_code == 404
        assert get(c).status_code == 401
        c.post(BASE + "/session", data={"password": "wrong"})
        assert get(c).status_code == 401
        assert c.post(BASE + "/session", data={"password": PASSWORD},
                      headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        login(c)
        assert "dashboard.js" in c.get(BASE).text
        assert "no-store" in get(c).headers["cache-control"]
        old = c.cookies[COOKIE]
        c.post(BASE + "/session", data={"logout": "1"})
        c.cookies.set(COOKIE, old)
        assert get(c).status_code == 401
    monkeypatch.delenv("CAREER_ADMIN_PASSWORD")
    with TestClient(create_app(model=Model())) as c:
        assert c.get(BASE).status_code == 404
        assert get(c).status_code == 401


def test_limits_and_no_activity(env):
    with TestClient(create_app(model=Model())) as c:
        login(c)
        assert c.get(DATA).status_code == 400
        assert get(c, DAY, DAY - timedelta(days=1)).status_code == 400
        assert get(c, DAY - timedelta(days=366)).status_code == 400
        d = get(c, DAY - timedelta(days=29)).json()
        assert len(d["series"]) == 30 and d["dialogs"] == 0
        assert d["conversion"] is None and d["average"] is None and d["giga"] is None


def test_aggregates_and_boundaries(env):
    start = int(datetime.combine(DAY, datetime.min.time(), ZONE).timestamp())
    now = time.time()
    first = Snapshot(anonymous_id="never-return-this", started=start, last_active=now, stage="map",
                     first_map_at=now, user_messages=2, assistant_messages=2, cache_hits=3,
                     cache_misses=1, interests_selected=True, profile_filled=True, quick_replies=1)
    env.save(first)
    first.user_messages += 1
    first.assistant_messages += 1
    env.save(first)
    env.save(Snapshot(started=start+1, last_active=now-4000, stage="refine", user_messages=2,
                      assistant_messages=2, quick_replies=1, cache_misses=1))
    env.save(Snapshot(started=start+2, last_active=now, stage="profile", user_messages=1,
                      assistant_messages=1, quick_replies=1))
    env.save(Snapshot(started=start+3, last_active=now, user_messages=1, assistant_messages=0))
    for ts in (start-1, start+86400):
        env.save(Snapshot(started=ts, last_active=ts, user_messages=1, assistant_messages=1))
    app = create_app(model=Model())
    with TestClient(app) as c:
        login(c)
        h = int(now // 3600)
        app.state.metrics.add({(h, "llm.decision.requests"): 5, (h, "llm.review.requests"): 3,
                               (h, "role.private"): 2})
        response = get(c)
        assert all(k not in response.text for k in ("never-return-this", "anonymous_id", "role.private"))
        d = response.json()
        assert (d["dialogs"], d["maps"], d["without"], d["conversion"]) == (3, 1, 2, 0.3333)
        assert (d["average"], d["responses"], d["local"]) == (4, 6, 3)
        assert d["interests"] == d["via"] == d["filled"] == 1
        assert d["active_stages"] == {"profile": 1}
        assert d["hits"] == 3 and d["misses"] == 2
        assert d["stages"] == {"active": 1, "refine": 1}
        assert d["giga"]["decisions"] == 5 and d["giga"]["reviews"] == 3
        assert sum(r[1] for r in d["series"]) == 3 and sum(r[2] for r in d["series"]) == 1
        weekly = get(c, DAY - timedelta(days=6)).json()
        assert len(weekly["series"]) == 7 and weekly["dialogs"] == 4


def test_real_chat_route_and_unavailable_storage(env):
    with TestClient(create_app(model=Model(), catalog=demo)) as c:
        login(c)
        sid = c.post("/api/v1/chat", json={"message": "Привет!"}).json()["session_id"]
        c.post("/api/v1/chat", json={"message": "Спасибо", "session_id": sid})
        response = get(c)
        assert sid not in response.text and "Привет" not in response.text
        d = response.json()
        assert d["local"] == 2 and d["average"] == 4 and d["without"] == d["dialogs"] == 1
    with open(env.path, "wb") as f:
        f.write(b"invalid data" * 100)
    with TestClient(create_app(model=Model())) as c:
        assert c.post(BASE + "/session", data={"password": PASSWORD}).status_code == 503
        assert get(c).status_code == 401
