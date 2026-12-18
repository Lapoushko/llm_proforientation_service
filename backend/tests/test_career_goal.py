"""Regression cases for Russian career goals backed by English catalog titles."""
from backend.career_goal import ROLES, career_goal
from catalog_rag.search import query_tokens


def test_trader_goal():
    for message in ("Хочу стать трейдером", "Покажи карту трейдера", "Интересуюсь трейдингом"):
        assert "trader" in query_tokens(message)
        assert career_goal([], message)


def test_trader_follow_up():
    history = [{"user": "Хочу стать трейдером"}]
    for message in ("Опыта нет", "Знаю Excel", "Не знаю"):
        assert career_goal(history, message)
    for message in ("Не хочу быть трейдером", "Передумал"):
        assert not career_goal(history, message)
    assert not career_goal([], "У моего друга профессия трейдер")


def test_career_change_and_context():
    history = [{"user": "Хочу стать трейдером"}]
    assert career_goal(history, "Хочу стать аналитиком") == "Data Analyst"
    assert career_goal(history, "Передумал, хочу стать юристом") == "Право"
    assert career_goal(history, "Знаю Python") == "Junior Trader"
    assert career_goal([], "Знаю Python") is None
    assert career_goal([], "Сравни юриста и аналитика") is None
    assert career_goal([], "Хочу стать системным аналитиком") == "Системный анализ"
    assert career_goal([], "Хочу стать бизнес-аналитиком") == "Бизнес-анализ"


def test_all_catalog_goal_aliases():
    for title, (peer, aliases) in ROLES.items():
        assert peer in ROLES and peer != title
        assert career_goal([], "Покажи карту " + title) == title
        for alias in aliases.split("|"):
            assert career_goal([], "Хочу стать " + alias) == title, alias
