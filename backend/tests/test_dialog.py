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
        original_search = demo.search_catalog
        monkeypatch.setattr(demo, "search_catalog", lambda *args: [])
        response = client.post(CHAT, json={"message": "А что по второй роли?", "session_id": sid}).json()
        assert "VBA" in response["message"] and response["status"] == "clarify"
        for text in ["Какой первый шаг?", "Расскажи о навыках"]:
            client.post(CHAT, json={"message": text, "session_id": sid})
            previous = model.inputs[-1]["previous_map"]
            assert previous[1]["number"] == 2
            assert previous[1]["role"]["id"] == "role-2"
            assert previous[1]["steps"][0]["id"] == "item-2"
        monkeypatch.setattr(demo, "search_catalog", original_search)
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
        assert result["status"] == "clarify"
        assert client.post(CHAT, json={"message": "Только статьи и курсы"}).json()["status"] == "ready"
        assert set(calls[-1]) == {"course", "article"}
        client.post(CHAT, json={"message": "Хочу только стать аналитиком"})
        assert "course" in calls[-1]
        assert client.post(CHAT, json={"message": "Только вакансии"}).json()["status"] == "clarify"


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
        assert result["status"] == "clarify" and not result["hypotheses"]


def test_explore_before_recommending_and_accept_direct_requests():
    model = ready_model()
    with TestClient(create_app(model=model, catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "Я не знаю, кем хочу стать"}).json()
        assert first["status"] == "clarify" and not model.inputs
        sid = first["session_id"]
        second = client.post(CHAT, json={"message": "Разбирал опрос группы", "session_id": sid}).json()
        assert second["status"] == "clarify" and second["message"] != first["message"]
        assert model.inputs[-1]["stage"] == "explore" and not model.inputs[-1]["materials"]
        third = client.post(CHAT, json={"message": "Предложи роли по SQL и VBA", "session_id": sid}).json()
        assert third["status"] == "ready" and "?" in third["message"]
        assert len(model.inputs[-1]["history"]) == 2
        assert client.post(CHAT, json={"message": "Предложи роли по SQL и VBA"}).json()["status"] == "ready"


def test_exploration_question_requires_moderation():
    model = Model()
    model.allow = False
    with TestClient(create_app(model=model, catalog=demo)) as client:
        sid = client.post(CHAT, json={"message": "С чего начать?"}).json()["session_id"]
        response = client.post(CHAT, json={"message": "Увлекался историей", "session_id": sid}).json()
        assert response["status"] == "clarify" and response["message"] != model.decision["message"]


def test_invalid_generation_can_only_recover_explicit_matches():
    model = Model()
    model.decision = None
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = client.post(CHAT, json={"message": "Предложи роли по SQL и VBA"}).json()
        assert result["status"] == "ready"
        assert [h["steps"][0]["skill"] for h in result["hypotheses"]] == ["SQL", "VBA"]
        assert client.post(CHAT, json={"message": "Предложи SQL без VBA"}).status_code == 503


def test_exploration_fallback_reflects_activity():
    model = Model()
    model.decision = None
    with TestClient(create_app(model=model, catalog=demo)) as client:
        sid = client.post(CHAT, json={"message": "С чего начать?"}).json()["session_id"]
        result = client.post(CHAT, json={"message": "Анализировал опрос", "session_id": sid}).json()
        assert result["status"] == "clarify" and "закономерность" in result["message"]


def test_missing_then_refine_without_repeating_stale_search(monkeypatch):
    model = ready_model()
    calls = []
    search = demo.search_catalog

    def track(query, types, limit):
        calls.append(query)
        return search(query, types, limit) if "SQL" in query else []

    monkeypatch.setattr(demo, "search_catalog", track)
    with TestClient(create_app(model=model, catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "Астрономия"}).json()
        assert first["status"] == "clarify" and "?" in first["message"]
        session = {"session_id": first["session_id"]}
        for reply in ("Не знаю", "астрономия!"):
            result = client.post(CHAT, json={**session, "message": reply}).json()
            assert result["message"] != first["message"]
        assert len(calls) == 2 and not model.inputs
        detail = "Мне интересны отчёты SQL и VBA"
        result = client.post(CHAT, json={**session, "message": detail}).json()
        assert result["status"] == "ready" and result["session_id"] == first["session_id"]
        assert calls[2:] == [detail, detail]


def test_two_questions_then_limit_with_social_pause_and_new_topic(monkeypatch):
    model = ready_model()
    calls = []

    def empty(query, types, limit):
        calls.append((query, types))
        return []

    monkeypatch.setattr(demo, "search_catalog", empty)
    with TestClient(create_app(model=model, catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "Только курсы по астрономии"}).json()
        sid = first["session_id"]

        def send(message):
            return client.post(CHAT, json={"message": message, "session_id": sid}).json()

        send("Спасибо")
        second = send("Изучать звёзды")
        for result in (first, second):
            assert result["status"] == "clarify" and not result["hypotheses"]
            assert result["message"].count("?") == 1
            assert "каталог" not in result["message"].lower()
        assert first["message"] != second["message"]
        assert calls[-1] == ("Изучать звёзды", ["course"])
        final = send("Не знаю")
        assert final["status"] == "insufficient_catalog" and "?" not in final["message"]
        assert len(calls) == 4 and not model.inputs
        new = send("Я передумал, теперь хочу заниматься рисованием")
        assert new["status"] == "clarify" and len(calls[-1][1]) > 1


def test_new_interest_after_missing_test(monkeypatch):
    monkeypatch.setattr(demo, "search_catalog", lambda *args: [])
    with TestClient(create_app(model=ready_model(), catalog=demo)) as client:
        result = client.post(CHAT, json={"message": "Только стажировки по астрономии"}).json()
        def send(message):
            return client.post(CHAT, json=dict(session_id=result["session_id"], message=message)).json()

        send("Не знаю")
        assert send("Нет")["status"] == "insufficient_catalog"
        test = send("Есть ли в каталоге тест, который поможет уточнить мои интересы?")
        assert "Подходящего теста" in test["message"]
        assert send("люблю математику")["status"] == "clarify"


def test_useful_detail_can_finish_before_second_question():
    model = ready_model()
    valid = model.decision
    model.decision = dict(status="insufficient_catalog", message="", hypotheses=[])
    with TestClient(create_app(model=model, catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "Хочу подобрать профессию"}).json()
        assert first["status"] == "clarify"
        model.decision = valid
        ready = client.post(CHAT, json={"message": "Мне интересны SQL и VBA",
                                        "session_id": first["session_id"]}).json()
        assert ready["status"] == "ready" and len(ready["hypotheses"]) == 2
        model.decision = dict(status="insufficient_catalog", message="", hypotheses=[])
        again = client.post(CHAT, json={"message": "Поищи другие направления",
                                        "session_id": first["session_id"]}).json()
        assert again["message"] == first["message"]
