from fastapi.testclient import TestClient

from backend.admin import BASE
from backend.smoke_test import Model, create_app, demo
from backend.tests.test_admin import login, env

CHAT = "/api/v1/chat"
SUPPORT = "/api/v1/operator"
DESK = "/operator"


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
        assert client.get(BASE + "/operator", follow_redirects=False).headers["location"] == DESK
        assert client.post(CHAT, json=dict(session_id=sid, message="SQL")).status_code == 409
        assert student("poll", ticket="other").status_code == 404
        for _ in range(2):
            assert student("send", ticket=ticket, message="Нужна помощь", nonce="1").is_success
        login(client)
        assert "operator.js" in client.get(DESK).text
        assert client.get(BASE + "/assets/operator.js").is_success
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
        login(client)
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
