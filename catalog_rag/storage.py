"""SQLite служит локальным снимком. Поиск работает с объектами Item без SQL."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .records import Item

DEFAULT_DB = Path(__file__).parent / ".local" / "catalog.sqlite3"


def save(path: Path, items: list[Item]) -> None:
    if not items:
        raise ValueError("Пустой импорт не может заменить каталог")
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE TABLE IF NOT EXISTS catalog (id TEXT PRIMARY KEY, item TEXT NOT NULL)")
        # Одна транзакция сохраняет предыдущий каталог при коллизии ID.
        db.execute("DELETE FROM catalog")
        db.executemany("INSERT INTO catalog VALUES (?, ?)",
                       ((item.id, item.model_dump_json()) for item in items))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kg_items'").fetchone():
            from .knowledge_db import project
            project(db, items)


def load(path: Path) -> list[Item]:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return [Item.model_validate_json(row[0])
                for row in db.execute("SELECT item FROM catalog ORDER BY id")]
