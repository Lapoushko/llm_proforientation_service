import json

from fastapi.testclient import TestClient

from backend import demo
from backend.main import create_app
from backend.smoke_test import Model, proposal

NEXT = "/api/v1/events/next"


def test_map_order_and_short_map():
    model = Model()
    first = proposal("role-1", "item-1")
    second = proposal("role-2", "item-2")
    model.decision = dict(status="ready", message="", hypotheses=[first, second])
    with TestClient(create_app(model=model, catalog=demo)) as client:
        for extra in (False, True):
            sid = client.post("/api/v1/chat", json={"message": "Дай карту SQL"}).json()["session_id"]
            if extra:
                first["steps"].append(second["steps"][0])
            r = client.post("/api/v1/chat", json={"message": "SQL Excel", "session_id": sid}).json()
            steps = [(h["role"]["id"], s["item"]["id"], s["item"]["title"])
                     for h in r["hypotheses"] for s in h["steps"]]
            rows = r["checklist"]
            assert len(rows) == 3
            assert [(x["role_id"], x["item_id"], x["title"]) for x in rows if x["action"] == "step"] == steps
            if not extra:
                assert rows[2]["action"] == "practice"
                assert rows[2]["item_id"] == rows[0]["item_id"]


def test_event_calendar(tmp_path, monkeypatch):
    path = tmp_path / "events.json"
    monkeypatch.setenv("CAREER_EVENTS_FILE", str(path))
    def event(key, year):
        return dict(id=key, title="Аналитика, " + "данные; " * 20,
                    start=f"{year}-06-01T10:00:00+05:00", end=f"{year}-06-01T11:00:00+05:00",
                    description="Первая строка\r\nBEGIN:VEVENT", url="https://example.org/meeting")
    path.write_text(json.dumps([event("later", 2099), event("past", 2000), event("soon", 2098)]))
    with TestClient(create_app(model=Model(), catalog=demo, demo_enabled=True)) as c:
        data = c.get(NEXT).json()
        assert not data["demo"] and data["event"]["id"] == "soon"
        assert c.get("/api/v1/events/past.ics").status_code == 404
        file = c.get("/api/v1/events/soon.ics")
        assert file.headers["content-type"].startswith("text/calendar")
        assert "attachment" in file.headers["content-disposition"]
        assert file.content.endswith(b"END:VCALENDAR\r\n")
        assert all(len(line) <= 75 for line in file.content.split(b"\r\n"))
        assert file.text.count("\r\nBEGIN:VEVENT") == 1
        assert "DTSTART:20980601T050000Z" in file.text
        assert "URL:https://example.org/meeting" in file.text
        assert data["event"]["title"][:9] in file.text
        path.write_text("[]")
        assert c.get(NEXT).json() == {"event": None, "demo": False}
        assert c.get("/api/v1/events/soon.ics").status_code == 404
        path.write_text(json.dumps([dict(event("bad", 2099), start="2099-01-01T12:00")]))
        assert c.get(NEXT).status_code == 503


def test_demo_is_explicit(monkeypatch):
    monkeypatch.delenv("CAREER_EVENTS_FILE", raising=False)
    for enabled in (False, True):
        with TestClient(create_app(model=Model(), catalog=demo, demo_enabled=enabled)) as c:
            data = c.get(NEXT).json()
            assert data["demo"] is enabled
            if enabled:
                assert "ДЕМО" in data["event"]["title"]
                assert "ДЕМО" in c.get("/api/v1/events/" + data["event"]["id"] + ".ics").text
            else:
                assert data["event"] is None
