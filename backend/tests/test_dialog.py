from backend.smoke_test import Model, TestClient, create_app, demo, proposal
from backend.dialog import is_test_request

CHAT = "/api/v1/chat"


def ready_model():
    model = Model()
    model.decision = dict(status="ready", message="", hypotheses=[
        proposal("role-1", "item-1"), proposal("role-2", "item-2"),
    ])
    return model


def interview(messages):
    with TestClient(create_app(model=ready_model(), catalog=demo)) as client:
        sid = None
        replies = []
        for message in messages:
            response = client.post(CHAT, json={"message": message, "session_id": sid}).json()
            sid = response["session_id"]
            replies.append(response)
        return replies


def test_short_interest_needs_three_details_even_if_model_rushes():
    replies = interview(["Люблю SQL", "Спасибо", "SQL-запросы", "SQL-запросы!", "Отчёты для команды"])
    assert [r["status"] for r in replies] == ["clarify"] * 4 + ["ready"]
    assert all(not r["hypotheses"] and "checklist" not in r for r in replies[:-1])
    assert len({r["message"] for r in replies[:-1]}) == 4


def test_undecided_student_gets_an_extra_comparison():
    replies = interview(["Я не знаю, кем хочу стать", "Таблицы", "Отчёты", "Графики", "Сравнение продаж"])
    assert [r["status"] for r in replies] == ["clarify"] * 4 + ["ready"]


def test_complete_profile_and_explicit_request_can_finish_early():
    for text in ("Умею SQL, хочу стать аналитиком", "Составь карту по SQL без вопросов"):
        assert interview([text])[0]["status"] == "ready"
    assert interview(["Мне нравится математика", "Дай карту"])[-1]["status"] == "ready"
    assert interview(["Умею SQL, хочу стать аналитиком. Пока не хочу карту"])[0]["status"] == "clarify"


def test_previous_map_keeps_order_across_clarifications(monkeypatch):
    model = ready_model()
    with TestClient(create_app(model=model, catalog=demo)) as client:
        sid = client.post(CHAT, json={"message": "Дай карту SQL VBA"}).json()["session_id"]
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
        result = client.post(CHAT, json={"message": "Дай карту. Только курсы"}).json()
        assert calls[-1] == ["course"]
        assert [x["type"] for x in model.inputs[-1]["materials"]] == ["course"]
        assert result["status"] == "clarify"
        assert client.post(CHAT, json={"message": "Дай карту. Только статьи и курсы"}).json()["status"] == "ready"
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
        result = client.post(CHAT, json={"message": "Дай карту SQL"}).json()
        h = result["hypotheses"][0]
        assert h["reason"].strip() and h["skill_gaps"] == ["SQL"]
        assert len(h["steps"]) == 1 and h["steps"][0]["why"].strip()
        step["skill"] = " "
        result = client.post(CHAT, json={"message": "Дай карту SQL"}).json()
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
        reply = client.post(CHAT, json={"message": "Предложи SQL без VBA"}).json()
        assert reply["status"] == "clarify" and not reply["hypotheses"]
        resume = client.post(CHAT, json={"message": "Подбери карьерные направления по моему резюме. SQL"}).json()
        assert resume["status"] == "clarify" and resume["message"]


def test_exploration_fallback_reflects_activity():
    model = Model()
    model.decision = None
    with TestClient(create_app(model=model, catalog=demo)) as client:
        sid = client.post(CHAT, json={"message": "С чего начать?"}).json()["session_id"]
        result = client.post(CHAT, json={"message": "Анализировал опрос", "session_id": sid}).json()
        assert result["status"] == "clarify" and "закономерность" in result["message"]


def test_timeout_uses_the_current_topic():
    from backend.gigachat import ProviderTimeout

    async def timeout(system, data):
        raise ProviderTimeout

    model = Model()
    model.complete = timeout
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = client.post(CHAT, json={"message": "Мне нравится рисовать"}).json()
        assert result["status"] == "clarify" and "визуальное" in result["message"]
        second = client.post(CHAT, json={"message": "Рисовать макеты", "session_id": result["session_id"]}).json()
        assert second["message"] != result["message"]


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
        detail = "Мне интересны отчёты SQL и VBA. Дай карту"
        result = client.post(CHAT, json={**session, "message": detail}).json()
        assert result["status"] == "ready" and result["session_id"] == first["session_id"]
        assert calls[2:4] == [detail, detail]
        assert calls[4:] == [f"{role.title} {role.description}" for role in demo.ITEMS.values()
                             if role.type == "role"]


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
        math = send("люблю математику")
        assert math["status"] == "clarify" and "математ" in math["message"].lower()
        assert math["message"] != result["message"]
        assert send("Решаю задачи по статистике в Excel")["message"] != result["message"]


def test_test_intent_distinguishes_qa_and_assessment():
    for text in ("Посоветуйте профессию тестировщика ПО", "Подскажите, как тестировать API",
                 "Есть ли тестирование ПО?", "Не хочу проходить тест", "Я прошёл тест",
                 "Хочу писать тесты на Python"):
        assert not is_test_request(text)
    for text in ("Хочу пройти тест", "Дай тест", "Нужен профориентационный тест",
                 "Есть ли в каталоге тест, который поможет уточнить мои интересы?",
                 "Можно ли пройти тест?"):
        assert is_test_request(text)


def test_search_variants():
    from catalog_rag.search import query_tokens
    for query, term in (("люблю математику", "математика"), ("Эксель", "excel"), ("пайтон", "python")):
        assert term in query_tokens(query)


def test_repeated_uncertainty_offers_a_way_out(monkeypatch):
    monkeypatch.setattr(demo, "search_catalog", lambda *args: [])
    with TestClient(create_app(model=ready_model(), catalog=demo)) as client:
        for text in ("Не знаю", "фвы"):
            sid = None
            replies = []
            for _ in range(4):
                result = client.post(CHAT, json={"message": text, "session_id": sid}).json()
                sid = result["session_id"]
                replies.append(result["message"])
            assert len(set(replies)) == 4
            assert "оператор" in replies[-1].lower()
            assert "в этом направлении" not in replies[0]


def test_exclusions_survive_followups_and_can_be_reversed(monkeypatch):
    role = demo.ITEMS["role-2"].model_copy(update={"title": "Стажер Python"})
    monkeypatch.setitem(demo.ITEMS, "role-2", role)
    with TestClient(create_app(model=ready_model(), catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "Не люблю программирование, нравятся переговоры. Дай карту"}).json()
        assert not first["hypotheses"]
        def send(message):
            return client.post(CHAT, json={"message": message, "session_id": first["session_id"]}).json()
        assert not send("Знаю Python, подбери роли")["hypotheses"]
        assert send("Я передумал, хочу программировать на Python. Дай карту")["status"] == "ready"
        assert not send("Подбери варианты без SQL")["hypotheses"]


def test_exclusions_do_not_turn_inexperience_into_a_ban():
    from backend.context import update_exclusions
    assert update_exclusions([], "Не знаю SQL, хочу изучить Python") == []
    assert update_exclusions([], "Не люблю программирование и SQL, нравятся переговоры") == [
        "sql", "программирование"]
    assert update_exclusions([], "Не хочу Java, Python и SQL, знаю Excel") == ["java", "python", "sql"]
    assert update_exclusions(["java"], "Хочу JavaScript") == ["java"]


def test_excluded_skill_cannot_return_in_generated_step():
    model = ready_model()
    model.decision["hypotheses"][0]["steps"][0]["skill"] = "Python"
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = client.post(CHAT, json={"message": "Предложи роли без Python"}).json()
        assert result["status"] == "clarify" and not result["hypotheses"]


def test_shared_step_reserved_for_role_without_alternatives():
    model = ready_model()
    first, second = model.decision["hypotheses"]
    first["steps"].insert(0, dict(second["steps"][0], skill="VBA"))
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = client.post(CHAT, json={"message": "Дай карту SQL и VBA"}).json()
        assert [[s["item"]["id"] for s in h["steps"]] for h in result["hypotheses"]] == [
            ["item-1"], ["item-2"]]
        first["steps"] = [second["steps"][0]]
        result = client.post(CHAT, json={"message": "Дай карту SQL и VBA"}).json()
        assert result["status"] == "clarify" and not result["hypotheses"]


def test_review_compares_claims_and_materials_to_student_evidence():
    model = ready_model()
    model.decision["hypotheses"][0]["reason"] = "Вы уже проводили собеседования"
    original = model.complete
    reviews = []

    async def review(system, data):
        if "plans" in data:
            reviews.append(data)
            return {"allow": False}
        return await original(system, data)

    model.complete = review
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = client.post(CHAT, json={"message": "Дай карту. Люблю SQL и VBA, user@example.org"}).json()
        assert result["status"] == "clarify" and not result["hypotheses"]
    assert len(reviews) == 1
    assert "user@example.org" not in str(reviews)
    assert "SQL" in reviews[0]["student"]["message"]
    plan = reviews[0]["plans"][0]
    assert "собеседования" in plan["reason"]
    assert plan["role"]["title"] == demo.ITEMS["role-1"].title
    assert plan["steps"][0]["material"]["description"] == demo.ITEMS["item-1"].description


def test_role_search_rejects_autotests_for_design_and_cross_role_steps(monkeypatch):
    def card(item_id, type_, title, description):
        return demo.ITEMS["item-1"].model_copy(update={
            "id": item_id, "type": type_, "title": title, "description": description,
            "url": f"/catalog/{item_id}",
        })

    ux = card("ux", "role", "Стажер UI/UX дизайн", "Макеты в Figma и интервью пользователей")
    qa = card("qa", "role", "Стажер QA", "Автотесты интерфейсов в Selenium")
    figma = card("figma", "article", "Прототипирование в Figma", "Практика прототипирования")
    tests = card("aft", "article", "Написание UI-АФТ Python + Selenium", "Автотесты интерфейса")
    hiring = card("hiring", "article", "Интервью с кандидатом", "Подбор персонала")
    security = card("soc", "article", "SOC операционный центр кибербезопасности", "Защита систем")
    cards = {item.id: item for item in (ux, qa, figma, tests, hiring, security)}
    searches = []

    def search(query, types, limit):
        searches.append(query)
        if types == ["role"]:
            return [ux, qa]
        if query.startswith(ux.title):
            return [figma, tests, hiring, security]
        return [tests, hiring, security]

    monkeypatch.setattr(demo, "search_catalog", search)
    monkeypatch.setattr(demo, "get_catalog_item", cards.get)
    model = Model()
    model.decision = dict(status="ready", message="", hypotheses=[
        proposal("ux", "figma"), proposal("qa", "aft"),
    ])
    with TestClient(create_app(model=model, catalog=demo)) as client:
        body = {"message": "Дай карту по дизайну интерфейсов и QA"}
        valid = client.post(CHAT, json=body).json()
        assert valid["status"] == "ready"
        assert any(q.startswith(ux.title) for q in searches)
        assert any(q.startswith(qa.title) for q in searches)
        assert {m["id"]: m["role_ids"] for m in model.inputs[-1]["materials"]} == {
            "figma": ["ux"], "aft": ["qa"],
        }
        for item_id in ("aft", "hiring", "soc"):
            model.decision["hypotheses"][0] = proposal("ux", item_id)
            invalid = client.post(CHAT, json=body).json()
            assert invalid["status"] == "clarify" and not invalid["hypotheses"]


def test_useful_detail_can_finish_before_second_question():
    model = ready_model()
    valid = model.decision
    model.decision = dict(status="insufficient_catalog", message="", hypotheses=[])
    with TestClient(create_app(model=model, catalog=demo)) as client:
        first = client.post(CHAT, json={"message": "Хочу подобрать профессию"}).json()
        assert first["status"] == "clarify"
        model.decision = valid
        ready = client.post(CHAT, json={"message": "Мне интересны SQL и VBA. Умею строить отчёты",
                                        "session_id": first["session_id"]}).json()
        assert ready["status"] == "ready" and len(ready["hypotheses"]) == 2
        model.decision = dict(status="insufficient_catalog", message="", hypotheses=[])
        again = client.post(CHAT, json={"message": "Поищи другие направления",
                                        "session_id": first["session_id"]}).json()
        assert again["message"] == first["message"]
