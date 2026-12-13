from backend.admin import BASE
from backend.analytics import Snapshot
from backend.quick_replies import STARTERS, FIRST_STEPS, choose
from backend.smoke_test import Model, TestClient, create_app, demo
from backend.tests.test_admin import env, get, login

ROUTE = BASE + "/studies"
HEADERS = {"Origin": "http://testserver", "X-Puls-Admin": "study"}


def test_sources_and_no_search(env, monkeypatch):
    model = Model()
    model.fail = True
    def unexpected(*args, **kwargs):
        raise AssertionError("unexpected retrieval")
    monkeypatch.setattr(demo, "search_catalog", unexpected)
    env.save(Snapshot(user_messages=1, assistant_messages=1))
    with TestClient(create_app(model=model, catalog=demo)) as c:
        login(c)
        for i, question in enumerate(STARTERS, 1):
            assert choose(question + " Я знаю SQL.") is None
            r = c.post("/api/v1/chat", json={"message": question, "starter": i}).json()
            assert r["message"] == FIRST_STEPS[i-1]
            assert c.post("/api/v1/chat", json={"session_id": r["session_id"], "message": STARTERS[0],
                                               "starter": 1}).status_code == 200
        assert c.post("/api/v1/chat", json={"message": STARTERS[1]}).status_code == 200
        result = get(c).json()
        assert result["dialogs"] == 6
        assert result["starts"] == {"manual": 1, "1": 1, "2": 1, "3": 1, "4": 1}
        assert result["hits"] == result["misses"] == 0


def test_studies_private_and_persistent(env):
    study = dict(day="2026-12-01", name="Fixture", url="https://example.org", version="test",
                 participants=[dict(order="AB", A={"seconds":300}, B={"failure":True}),
                               dict(order="BA", A={}, B={})], improvements=[{}, {}, {}])
    with TestClient(create_app(model=Model())) as c:
        assert c.get(BASE+"/effectiveness", follow_redirects=False).status_code == 303
        assert c.get(BASE+"/assets/student.pdf").status_code == 404
        assert c.get(ROUTE).status_code == c.put(ROUTE, json=study).status_code == 401
        login(c)
        assert c.get(BASE+"/effectiveness").status_code == 200
        assert c.get(ROUTE).json() == []
        assert c.put(ROUTE, json=study).status_code == 403
        saved = c.put(ROUTE, json=study, headers=HEADERS).json()
        assert saved["revision"] == 1
        saved["improvements"][0]["status"] = "confirmed"
        assert c.put(ROUTE, json=saved, headers=HEADERS).status_code == 400
        saved["improvements"][0]["status"] = "testing"
        assert c.put(ROUTE, json=saved, headers=HEADERS).status_code == 200
        assert c.put(ROUTE, json=saved, headers=HEADERS).status_code == 409
    with TestClient(create_app(model=Model())) as c:
        login(c)
        row, = c.get(ROUTE).json()
        assert row["participants"][0]["B"]["failure"]
        assert row["participants"][0]["A"]["seconds"] == 300
        assert row["revision"] == 2 and get(c).json()["dialogs"] == 0


def test_restored_start_is_immutable(env):
    with TestClient(create_app(model=Model(), catalog=demo)) as c:
        result = c.post("/api/v1/chat", json={"message": STARTERS[2], "starter": 3}).json()
    with TestClient(create_app(model=Model(), catalog=demo)) as c:
        login(c)
        response = c.post("/api/v1/chat", json={"session_id": result["session_id"],
                                                "message": "Я изучаю SQL"})
        assert response.status_code == 200
        assert get(c).json()["starts"] == {"3": 1}
