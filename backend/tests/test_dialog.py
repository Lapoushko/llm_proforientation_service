from backend.smoke_test import Model, TestClient, create_app, demo, proposal

CHAT = "/api/v1/chat"


def ready_model():
    model = Model()
    model.decision = dict(status="ready", message="", hypotheses=[
        proposal("role-1", "item-1"), proposal("role-2", "item-2"),
    ])
    return model


def test_previous_map_keeps_order_across_clarifications(monkeypatch):
    model = ready_model()
    with TestClient(create_app(model=model, catalog=demo)) as client:
        sid = client.post(CHAT, json={"message": "SQL VBA"}).json()["session_id"]
        model.decision = Model().decision
        monkeypatch.setattr(demo, "search_catalog", lambda *args: [])
        for text in ["А что по второй роли?", "Какой первый шаг?"]:
            client.post(CHAT, json={"message": text, "session_id": sid})
            previous = model.inputs[-1]["previous_map"]
            assert previous[1]["number"] == 2
            assert previous[1]["role"]["id"] == "role-2"
            assert previous[1]["steps"][0]["id"] == "item-2"
        client.post(CHAT, json={"message": "SQL"})
        assert model.inputs[-1]["previous_map"] == []


def test_topic_change_replaces_old_interests_but_keeps_test_results(monkeypatch):
    model = ready_model()
    queries = []
    search = demo.search_catalog

    def track(query, types, limit):
        queries.append(query)
        return search(query, types, limit)

    monkeypatch.setattr(demo, "search_catalog", track)
    with TestClient(create_app(model=model, catalog=demo, demo_enabled=True)) as client:
        sid = client.post(CHAT, json={"message": "Python и SQL",
                                      "demo_profile_id": "partial-data-profile"}).json()["session_id"]
        model.decision = Model().decision
        for text in ["Я передумал, хочу заниматься дизайном интерфейсов", "Какие навыки нужны?"]:
            client.post(CHAT, json={"message": text, "session_id": sid})
            assert "дизайном" in queries[-1] and "Python" not in queries[-1]
            assert "interests" not in model.inputs[-1]["profile"]
            assert model.inputs[-1]["profile"]["test_results"]
            assert not model.inputs[-1]["previous_map"]


def test_only_courses_restricts_search_and_rejects_stray_model_choice(monkeypatch):
    model = ready_model()
    calls = []

    def unfiltered(query, types, limit):
        calls.append(types)
        return list(demo.ITEMS.values())

    monkeypatch.setattr(demo, "search_catalog", unfiltered)
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = client.post(CHAT, json={"message": "Только курсы"}).json()
        assert calls[-1] == ["course"]
        assert [x["type"] for x in model.inputs[-1]["materials"]] == ["course"]
        assert result["status"] == "insufficient_catalog"
        assert client.post(CHAT, json={"message": "Только статьи и курсы"}).json()["status"] == "ready"
        assert set(calls[-1]) == {"course", "article"}
        client.post(CHAT, json={"message": "Хочу только стать аналитиком"})
        assert "course" in calls[-1]
        assert client.post(CHAT, json={"message": "Только вакансии"}).json()["status"] == "insufficient_catalog"


def test_blank_steps_are_removed_before_ready():
    model = ready_model()
    role = model.decision["hypotheses"][0]
    role.update(reason=" ", skill_gaps=[" "])
    step = role["steps"][0]
    role["steps"].insert(0, dict(step, why=" "))
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = client.post(CHAT, json={"message": "SQL"}).json()
        h = result["hypotheses"][0]
        assert h["reason"].strip() and h["skill_gaps"] == ["SQL"]
        assert len(h["steps"]) == 1 and h["steps"][0]["why"].strip()
        step["skill"] = " "
        result = client.post(CHAT, json={"message": "SQL"}).json()
        assert result["status"] == "insufficient_catalog" and not result["hypotheses"]
