"""Regression cases for Russian career goals backed by English catalog titles."""
from backend.dialog import trading_goal
from catalog_rag.search import query_tokens


def test_trader_goal():
    for message in ("Хочу стать трейдером", "Покажи карту трейдера", "Интересуюсь трейдингом"):
        assert "trader" in query_tokens(message)
        assert trading_goal([], message)


def test_trader_follow_up():
    history = [{"user": "Хочу стать трейдером"}]
    for message in ("Опыта нет", "Знаю Excel", "Не знаю"):
        assert trading_goal(history, message)
    for message in ("Не хочу быть трейдером", "Передумал", "Хочу стать аналитиком"):
        assert not trading_goal(history, message)
    assert not trading_goal([], "У моего друга профессия трейдер")
