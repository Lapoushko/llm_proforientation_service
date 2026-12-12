"""Импорт из локальной папки или запуск на синтетическом наборе."""

import argparse
import os
from collections import Counter
from pathlib import Path

from .fixture import demo_items
from .importers import load_sources
from .storage import DEFAULT_DB, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", type=Path)
    source.add_argument("--demo", action="store_true")
    parser.add_argument("--db", type=Path, default=Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB)))
    args = parser.parse_args()
    items = demo_items() if args.demo else load_sources(args.source)
    save(args.db, items)
    print(args.db, len(items), dict(Counter(i.format_name or i.type for i in items)))


if __name__ == "__main__":
    main()
