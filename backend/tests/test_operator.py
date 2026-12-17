import pytest
from fastapi.testclient import TestClient

from backend.admin import BASE, COOKIE, OPERATOR_COOKIE
from backend.smoke_test import Model, create_app, demo
from backend.tests.test_admin import PASSWORD, get, login, env

CHAT = "/api/v1/chat"
SUPPORT = "/api/v1/operator"
DESK = "/operator"


OPERATOR_PASSWORD = "operator-fixture-only"


@pytest.fixture(autouse=True)
def operator_config(monkeypatch):
    monkeypatch.setenv("CAREER_OPERATOR_PASSWORD", OPERATOR_PASSWORD)


def login_operator(client):
    response = client.post(DESK + "/session", data={"password": OPERATOR_PASSWORD}, follow_redirects=False)
    assert response.headers["location"] == DESK
    assert OPERATOR_COOKIE in client.cookies


def test_separate_permissions(env):
    with TestClient(create_app(model=Model(), analytics=env)) as client:
        login(client)
        assert OPERATOR_COOKIE not in client.cookies
        assert 'href="/operator"' not in client.get(BASE).text
        assert 'href="/"' not in client.get(BASE).text
        assert '/operator' not in client.get(BASE + "/assets/dashboard.js").text
        assert client.get(BASE + "/assets/operator.js").status_code == 404
        assert client.get(DESK + "/assets/operator.js").status_code == 404
        assert client.post(DESK + "/session", data={"password": PASSWORD},
                           follow_redirects=False).headers["location"] == DESK + "#error"
        client.cookies.set(OPERATOR_COOKIE, client.cookies[COOKIE], path=DESK)
        assert client.post(DESK, json={"action": "list"},
                           headers={"X-Puls-Admin": "operator"}).status_code == 401
        client.cookies.clear()
        login_operator(client)
        assert COOKIE not in client.cookies
        assert get(client).status_code == 401
        client.cookies.set(COOKIE, client.cookies[OPERATOR_COOKIE], path=BASE)
        assert get(client).status_code == 401
        client.cookies.clear()
        login(client)
        login_operator(client)
        client.post(DESK + "/session", data={"logout": "1"})
        assert OPERATOR_COOKIE not in client.cookies
        assert get(client).is_success


@pytest.mark.parametrize("secret", ["", PASSWORD])
def test_operator_requires_distinct_password(env, monkeypatch, secret):
    monkeypatch.setenv("CAREER_OPERATOR_PASSWORD", secret)
    with TestClient(create_app(model=Model(), analytics=env)) as client:
        login(client)
        assert get(client).is_success
        assert client.get(DESK).status_code == 404
        assert client.post(CHAT, json={"message": "оператор"}).status_code == 503


def test_direct_request_without_model(env):
    model = Model()
    with TestClient(create_app(model=model, catalog=demo, analytics=env)) as client:
        for message in ("хочу обратиться к оператору", "Вызвать оператора", "оператор",
                        "Соедините меня с живым оператором, пожалуйста"):
            first = client.post(CHAT, json={"message": message}).json()
            sid = first["session_id"]
            ticket = first["operator_ticket"]
            again = client.post(CHAT, json=dict(session_id=sid, message=message)).json()
            assert again["operator_ticket"] == ticket
            result = client.post(SUPPORT, json=dict(session_id=sid, ticket=ticket, action="poll"))
            assert result.json()["state"] == "waiting"
        assert not model.inputs
        career = client.post(CHAT, json={"message": "Хочу работать оператором станка"}).json()
        assert "operator_ticket" not in career


def test_transfer_and_resume(env):
    model = Model()
    with TestClient(create_app(model=model, catalog=demo, analytics=env)) as client:
        sid = client.post(CHAT, json={"message": "Привет"}).json()["session_id"]

        def student(action, **fields):
            return client.post(SUPPORT, json=dict(session_id=sid, action=action, **fields))

        def operator(action, **fields):
            return client.post(DESK, headers={"X-Puls-Admin": "operator"},
                               json=dict(action=action, **fields))

        ticket = student("start").json()["ticket"]
        assert student("start").json()["ticket"] == ticket
        assert operator("list").status_code == 401
        assert "Вход для оператора" in client.get(DESK).text
        assert client.get(BASE + "/operator", follow_redirects=False).status_code == 404
        assert client.post(CHAT, json=dict(session_id=sid, message="SQL")).status_code == 409
        assert student("poll", ticket="other").status_code == 404
        for _ in range(2):
            assert student("send", ticket=ticket, message="Нужна помощь", nonce="1").is_success
        login_operator(client)
        assert "operator.js" in client.get(DESK).text
        assert client.get(DESK + "/assets/operator.js").is_success
        assert client.post(DESK, json=dict(action="list")).status_code == 403
        queue = operator("list").json()["queue"]
        assert queue[0]["count"] == 1 and sid not in str(queue)
        claimed = operator("claim", ticket=ticket).json()
        assert [m["role"] for m in claimed["messages"]] == ["student", "bot", "student"]
        assert student("poll", ticket=ticket).json()["state"] == "active"
        for _ in range(2):
            assert operator("send", ticket=ticket, message="Слушаю", nonce="1").is_success
        first = client.cookies
        client.cookies = {}
        login_operator(client)
        assert operator("claim", ticket=ticket).status_code == 409
        assert operator("send", ticket=ticket, message="Нет", nonce="2").status_code == 409
        client.cookies = first
        assert operator("close", ticket=ticket).is_success
        result = student("poll", ticket=ticket, offset=1).json()
        assert result["state"] == "closed"
        assert result["messages"] == [{"role": "operator", "text": "Слушаю"}]
        assert not model.inputs
        assert client.post(CHAT, json=dict(session_id=sid, message="Спасибо")).is_success
        new = student("start").json()["ticket"]
        assert new != ticket
        assert student("close", ticket=new).json()["state"] == "closed"
        assert not operator("list").json()["queue"]


def test_operator_recommends_catalog_map(env):
    from backend.tests.test_contract import check

    model = Model()
    with TestClient(create_app(model=model, catalog=demo, analytics=env)) as client:
        first = client.post(CHAT, json={"message": "оператор"}).json()
        ticket = first["operator_ticket"]
        def desk(action, **fields):
            return client.post(DESK, headers={"X-Puls-Admin": "operator"},
                               json=dict(action=action, ticket=ticket, **fields))

        def poll(offset=0):
            response = client.post(SUPPORT, json=dict(session_id=first["session_id"], action="poll",
                                                       ticket=ticket, offset=offset))
            return check(response, 200, SUPPORT)["messages"]

        login(client)
        login_operator(client)
        assert desk("search", kind="role", query="SQL").status_code == 409
        assert desk("claim").is_success
        assert len(desk("search", kind="role", query="SQL").json()["items"]) == 2
        assert desk("search", kind="course", query="VBA").json()["items"][0]["id"] == "item-2"
        roles = [dict(role_id=f"role-{n}", reason="Интерес к данным", skill_gaps=[skill],
                      steps=[dict(item_id=f"item-{n}", skill=skill, why="Практика по теме")])
                 for n, skill in enumerate(("SQL", "VBA"), 1)]
        def publish(rows):
            return desk("recommend", nonce="map", message="Карта", hypotheses=rows)

        assert publish([roles[0], roles[0]]).status_code == 400
        assert publish([roles[0], dict(roles[1], role_id="missing")]).status_code == 400
        assert not poll()
        assert publish(roles).is_success
        assert publish(roles).is_success
        assert not poll(1)
        totals = get(client).json()["operators"]["totals"]
        assert totals["maps"] == totals["with_map"] == 1
        assert totals["steps"] == totals["roles"] == 2
        message, = poll()
        assert message["hypotheses"][0]["role"]["title"] == demo.ITEMS["role-1"].title
        assert len(message["checklist"]) == 3
        assert desk("list").json()["recommendations"] == message["hypotheses"]
        assert desk("send", message="Есть вопросы?", nonce="next").is_success
        assert poll(1)[0]["text"] == "Есть вопросы?"
        assert not model.inputs


def test_operator_report_and_rating(env):
    import sqlite3
    from contextlib import closing

    app = create_app(model=Model(), catalog=demo, analytics=env)
    with TestClient(app) as client:
        result = client.post(CHAT, json={"message": "оператор"}).json()
        sid, ticket = result["session_id"], result["operator_ticket"]

        def student(action, **fields):
            return client.post(SUPPORT, json=dict(session_id=sid, ticket=ticket, action=action, **fields))

        def operator(action, **fields):
            return client.post(DESK, headers={"X-Puls-Admin": "operator"},
                               json=dict(action=action, ticket=ticket, **fields))

        login(client)
        login_operator(client)
        assert get(client).json()["operators"]["live"]["waiting"] == 1
        assert student("rate", rating=5).status_code == 400
        for _ in range(2):
            assert operator("claim").is_success
            assert student("send", message="Частная реплика", nonce="s").is_success
            assert operator("send", message="Частный ответ", nonce="a", status="clarify").is_success
        assert get(client).json()["operators"]["live"]["active"] == 1
        assert operator("close").is_success
        assert student("rate", rating=6).status_code == 400
        assert student("rate", rating=2).is_success
        assert student("rate", rating=5).is_success
        ticket = client.post(CHAT, json=dict(session_id=sid, message="оператор")).json()["operator_ticket"]
        assert student("close").is_success
        assert student("rate", rating=4).status_code == 400
        stats = get(client).json()["operators"]
        assert stats["answered"] == stats["accepted"] == stats["completed"] == 1
        assert stats["totals"]["requests"] == 2 and stats["totals"]["repeated"] == 1
        assert stats["totals"]["reassigned"] == 0
        assert stats["totals"]["abandoned"] == stats["totals"]["unanswered"] == 1
        assert stats["totals"]["student"] == stats["totals"]["replies"] == stats["totals"]["questions"] == 1
        assert stats["ratings"] == [0, 0, 0, 0, 1]
        assert stats["outcomes"] == {"student": 1, "operator": 1}
        assert sum(row[1] for row in stats["series"]) == 2

    with closing(sqlite3.connect(env.path)) as db:
        records = db.execute("SELECT * FROM operator_requests").fetchall()
        assert len(records) == 2
        for secret in (sid, ticket, "Частная реплика", "Частный ответ"):
            assert secret not in str(records) and secret not in str(stats)
    with TestClient(create_app(model=Model(), catalog=demo, analytics=env)) as client:
        login(client)
        assert get(client).json()["operators"]["totals"] == stats["totals"]


def test_support_time_buckets():
    from backend.operator_stats import RequestStats, summarize

    rows = [RequestStats(started=0, accepted=5, answered=10, ended=30, outcome="operator"),
            RequestStats(started=3600, accepted=3615, answered=3640, outcome="expired")]
    stats = summarize(rows, 0, 86400, {})
    assert stats["first"] == 25 and stats["first_p90"] == 40
    assert stats["duration"] == 25 and stats["wait"] == 10
    assert stats["series"][:2] == [[0, 1, 1, 0], [3600, 1, 1, 0]]


def test_operator_restart_and_expiry(tmp_path):
    from backend.handoff import Ticket
    from backend.operator_stats import OperatorStats

    path = tmp_path / "report.sqlite3"
    stats = OperatorStats(path)
    active = Ticket()
    active.stats.started = 100
    stats.record(active.stats)
    expired = Ticket()
    expired.stats.started = 200
    stats.finish(expired, "expired")
    stats.flush()
    assert stats.report(0, 86400, {}, 3600)["outcomes"] == {"expired": 1}
    restarted = OperatorStats(path)
    result = restarted.report(0, 86400, {}, 3600)
    assert result["outcomes"] == {"expired": 1, "interrupted": 1}
    assert result["totals"]["unanswered"] == 2
    assert not restarted.report(86400, 172800, {}, 3600)["totals"]
