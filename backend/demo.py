"""Synthetic fixtures used only when explicitly enabled."""

from .catalog import CatalogRecord

PROFILE = {
    "education": "студент",
    "interests": ["работа с данными"],
    "test_results": [{"section": "числовая", "score": 7, "max_score": 10}],
}

_RECORDS = [
    ("role-1", "Стажер Data Analyst", "role", "Анализ данных, закономерности, отчёты и SQL"),
    ("role-2", "Стажер Analytics (SQL, VBA)", "role", "Анализ данных, автоматизация отчётов и VBA"),
    ("item-1", "Демонстрационный материал по SQL", "article", "Запросы SQL для анализа данных"),
    ("item-2", "Демонстрационный материал по VBA", "course", "Автоматизация отчётов и таблиц с VBA"),
]
ITEMS = {
    item_id: CatalogRecord(
        id=item_id, title=title, type=kind, description=description,
        source=f"Синтетическая фикстура / {item_id}",
        url=f"/catalog/{item_id}", link_kind="prototype",
    )
    for item_id, title, kind, description in _RECORDS
}


def search_catalog(query, types, limit):
    # The fixture has no external opportunities and never invents them.
    return [record for record in ITEMS.values() if record.type in types][:limit]


def get_catalog_item(item_id):
    return ITEMS.get(item_id)
