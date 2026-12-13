"""Импорт из локальной папки или запуск на синтетическом наборе."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path

from .fixture import demo_items
from .records import Item
from .importers import load_sources
from .storage import DEFAULT_DB, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", type=Path)
    source.add_argument("--demo", action="store_true")
    source.add_argument("--examples", action="store_true")
    parser.add_argument("--db", type=Path, default=None)
    args = parser.parse_args()
    if args.examples:
        if args.db is None or args.db.resolve() == DEFAULT_DB.resolve():
            parser.error("Для синтетических данных укажите отдельный --db")
        path = Path(__file__).parent / "examples" / "catalog.json"
        items = [Item.model_validate(row) for row in json.loads(path.read_text("utf8"))]
    else:
        items = demo_items() if args.demo else load_sources(args.source)
    args.db = args.db or Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB))
    save(args.db, items)
    print(args.db, len(items), dict(Counter(i.format_name or i.type for i in items)))


if __name__ == "__main__":
    main()
