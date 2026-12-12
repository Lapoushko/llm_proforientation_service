"""Вымышленные данные для локального демо, включая результат завершённой попытки."""

from .records import Item

PROFILES = {
    "partial-data-profile": {
        "education": "студент",
        "interests": ["работа с данными"],
        "test_results": [{"section": "числовая", "score": 7, "max_score": 12}],
    }
}


def demo_items():
    return [
        Item(title=title, type=kind, description=description, source=f"Синтетическая фикстура / {n}")
        for n, (title, kind, description) in enumerate([
            ("Стажёр Data Analyst", "role", "Python, SQL и визуализация данных"),
            ("Стажёр Android", "role", "Kotlin и мобильная разработка"),
            ("Запросы SQL", "article", "Группировка данных в таблицах"),
            ("Практикум Kotlin", "course", "Создание приложения Android"),
        ], 1)
    ]
