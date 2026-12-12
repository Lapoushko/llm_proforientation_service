"""Run an opt-in conversation against GigaChat through the FastAPI routes."""

import os

from fastapi.testclient import TestClient

from . import demo
from .main import create_app


def main():
    if not os.getenv("GIGACHAT_CREDENTIALS", "").strip():
        raise SystemExit("Заполните GIGACHAT_CREDENTIALS в backend/.env")

    messages = [
        "Помоги выбрать направление. С чего начать?",
        "Мне нравится искать закономерности и автоматизировать отчёты. "
        "Знаю Excel, хочу освоить SQL и VBA. Предложи две роли с планом.",
        "Найди только очное мероприятие по астрономии в Казани.",
    ]
    session_id = None
    statuses = []
    with TestClient(create_app(catalog=demo, demo_enabled=True)) as client:
        for message in messages:
            payload = {"message": message, "session_id": session_id}
            if session_id is None:
                payload["demo_profile_id"] = "partial-data-profile"
            response = client.post("/api/v1/chat", json=payload)
            if response.status_code != 200:
                raise SystemExit(f"HTTP {response.status_code}: {response.json()['error']['code']}")
            data = response.json()
            if session_id and data["session_id"] != session_id:
                raise SystemExit("Потерян контекст сессии")
            session_id = data["session_id"]
            statuses.append(data["status"])
            print(message, data["status"], data["message"], sep="\n")
            for hypothesis in data["hypotheses"]:
                print(hypothesis["role"]["title"])
                for step in hypothesis["steps"]:
                    item = step["item"]
                    card = client.get("/api/v1/catalog/" + item["id"])
                    if card.status_code != 200 or card.json()["title"] != item["title"]:
                        raise SystemExit("Карточка не совпадает с рекомендацией")
                    print("  ", item["title"])
    if statuses != ["clarify", "ready", "insufficient_catalog"]:
        raise SystemExit(f"Проверьте состояния диалога: {statuses}")


if __name__ == "__main__":
    main()
