import sqlite3
from contextlib import closing

from backend.smoke_test import Model, TestClient, demo, create_app, proposal
from backend.role_day import reserve, summary


class Actor(Model):
    calls = 0

    async def complete(self, system, data):
        if data.get("stage") == "role_day":
            self.calls += 1
            return reserve(data["role"], data["skill"]).model_dump()
        return await super().complete(system, data)


def test_all_paths_and_ratings(tmp_path, monkeypatch):
    db = tmp_path / "sessions.sqlite3"
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(db))
    model = Actor()
    model.decision = dict(status="ready", message="", hypotheses=[
        proposal("role-1","item-1"),proposal("role-2","item-2")])
    with TestClient(create_app(model=model, catalog=demo)) as c:
        def chat(sid=None):
            return c.post("/api/v1/chat", json=dict(session_id=sid,message="Дай карту SQL VBA")).json()
        first = chat()
        sid = first["session_id"]
        url = "/api/v1/role-day"
        for h in first["hypotheses"]:
            payload = dict(session_id=sid,role_id=h["role"]["id"])
            day = c.post(url,json=payload).json()
            assert h["role"]["title"] in day["tree"]["morning"]
            assert c.post(url,json=payload).json()==day
            partial = dict(**payload, scene_id=day["id"], path=[1])
            assert c.post(url, json=dict(partial, rating=4)).status_code == 400
            assert c.post(url, json=partial).status_code == 200
            assert c.post(url, json=payload).json()["path"] == [1]
            assert c.post(url, json=dict(partial, path=[])).json()["path"] == []
            endings=set()
            for i,b in enumerate(day["tree"]["branches"]):
                for j,o in enumerate(b["options"]):
                    endings.add(o["result"])
                    data=dict(**payload,scene_id=day["id"],path=[i,j])
                    assert c.post(url,json=data).json()["path"]==[i,j]
                    if i == j == 0:
                        row = next(r for r in summary(db, 0, 10**10) if r["title"] == h["role"]["title"])
                        assert row["total"] == 1 and sum(row["ratings"]) == 0
                    for rating in (1,4):
                        assert c.post(url,json=dict(**data,rating=rating)).json()["rating"]==rating
            assert len(endings)==4
            assert c.post(url,json=dict(**data,path2=[])).status_code==400
            assert c.post(url,json={**data,"path":[2,2]}).status_code==400
        assert model.calls==2
        rows=summary(db,0,10**10)
        assert len(rows)==2 and all(r["total"]==1 and r["ratings"]==[0,0,0,1] for r in rows)
        assert not summary(db,0,1)
        with closing(sqlite3.connect(db)) as conn:
            assert conn.execute("select user_messages,assistant_messages from dialogs").fetchall()==[(1,1)]
        other=chat()["session_id"]
        assert c.post(url,json={**data,"session_id":other}).status_code==409
        model.decision["hypotheses"][0]["reason"]="Другой вариант"
        chat(sid)
        assert c.post(url,json=data).status_code==409
        assert c.post(url,json=dict(session_id=sid,role_id="other")).status_code==409


def test_open_role_after_dialog_eviction(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_ANALYTICS_DB", str(tmp_path / "roles.db"))
    monkeypatch.setenv("CAREER_SESSION_LIMIT", "1")
    model = Actor()
    model.decision = dict(status="ready", message="", hypotheses=[
        proposal("role-1", "item-1"), proposal("role-2", "item-2")])
    with TestClient(create_app(model=model, catalog=demo)) as client:
        first = client.post("/api/v1/chat", json={"message": "Дай карту SQL VBA"}).json()
        assert client.post("/api/v1/chat", json={"message": "Java"}).status_code == 200
        response = client.post("/api/v1/role-day", json={
            "session_id": first["session_id"], "role_id": "role-1"})
        assert response.status_code == 200
        assert first["hypotheses"][0]["role"]["title"] in response.json()["tree"]["morning"]
        assert client.post("/api/v1/chat", json={"message": "SQL"}).status_code == 200
