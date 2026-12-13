"""Reproduce synthetic transcripts with python -m backend.audit_dialogs."""
import json
import os
from pathlib import Path


STARTS = (
    "Я выбираю, куда поступать.",
    "Я учусь на втором курсе.",
    "С чего начать?",
    "Я абитуриент, люблю математику.",
    "Я студент, делаю проект по SQL.",
    "Мне нравится искать ошибки в расчётах.",
    "Есть ли в каталоге тест, который поможет уточнить мои интересы?",
    "Я не знаю, кем хочу стать.",
    "Хочу попробовать автоматизацию, но сомневаюсь.",
    "Мне важно работать в команде. Какие задачи попробовать?",
)
CONTINUATIONS = (
    ("Люблю SQL и таблицы.", "Предложи карту по SQL и VBA."),
    ("Сначала хочу изучать дизайн.", "Точнее, люблю анализ данных. Покажи карту по SQL и VBA."),
    ("Привет!", "Есть ли в каталоге тест, который поможет уточнить мои интересы?"),
    ("Я умею SQL, интересуют только стажировки.", "Только стажировки по SQL.", "Нет, только стажировки."),
    ("Предложи карту по SQL и VBA.", "Расскажи о первой роли."),
)


def generate():
    from .smoke_test import Model, TestClient, create_app, demo, proposal

    class Script(Model):
        async def complete(self, system, data):
            if "history" not in data:
                return {"allow": True}
            if "карту по SQL и VBA" in data["message"]:
                roles = [proposal("role-1", "item-1"), proposal("role-2", "item-2")]
                roles[1].update(skill_gaps=["VBA"], reason="Интерес к автоматизации таблиц")
                roles[1]["steps"][0].update(skill="VBA", why="Попробуете автоматизировать отчёт")
                return dict(status="ready", message="Сравните анализ и автоматизацию.", hypotheses=roles)
            return dict(status="clarify", message="Какая задача заинтересовала вас больше всего?", hypotheses=[])

    with TestClient(create_app(model=Script(), catalog=demo, demo_enabled=True)) as c:
        for i, start in enumerate(STARTS):
            for j, pair in enumerate(CONTINUATIONS):
                sid = None
                turns = []
                for message in (start, *pair):
                    body = {"message": message}
                    if sid:
                        body["session_id"] = sid
                    elif i == 2:
                        body["demo_profile_id"] = "partial-data-profile"
                    response = c.post("/api/v1/chat", json=body)
                    response.raise_for_status()
                    result = response.json()
                    sid = result.pop("session_id")
                    assert len(result["hypotheses"]) in ((2, 3) if result["status"] == "ready" else (0,))
                    turns.append(dict(student=message, assistant=result))
                yield dict(case=f"D{i * 5 + j + 1:02d}", turns=turns)


if __name__ == "__main__":
    os.environ.update(CAREER_ANALYTICS_DB=":memory:", CAREER_METRICS_DB=":memory:",
                      CAREER_LOG_LEVEL="ERROR", GIGACHAT_CREDENTIALS="", CAREER_ADMIN_PASSWORD="")
    data = list(generate())
    assert len(data) == 50
    path = Path(__file__).with_name("audit-dialogs.jsonl")
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in data),
                    encoding="utf8", newline="\n")
    print(f"{len(data)} scenarios, {sum(len(row['turns']) for row in data)} turns")
