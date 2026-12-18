"""Build or remove the derived v1 graph without rewriting the catalog."""
import argparse
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .records import Item
from .skills import ALIASES, PREREQUISITES, TERMS, SkillGraph
from .sources import SOURCES, source_id
from .storage import DEFAULT_DB

# Both engines use the same constraints. The catalog is owned by its original importer.
TABLES = {
    "kg_sources": """id TEXT PRIMARY KEY, access TEXT NOT NULL, address TEXT NOT NULL,
        status TEXT NOT NULL, terms TEXT NOT NULL, synced_at TEXT""",
    "kg_skills": "id TEXT PRIMARY KEY, label TEXT NOT NULL, category TEXT NOT NULL",
    "kg_aliases": "alias TEXT PRIMARY KEY, skill TEXT NOT NULL REFERENCES {p}kg_skills(id)",
    "kg_requires": """skill TEXT NOT NULL REFERENCES {p}kg_skills(id),
        prerequisite TEXT NOT NULL REFERENCES {p}kg_skills(id),
        PRIMARY KEY(skill, prerequisite), CHECK(skill <> prerequisite)""",
    "kg_items": """id TEXT PRIMARY KEY REFERENCES {p}catalog(id) ON DELETE CASCADE,
        source_id TEXT NOT NULL REFERENCES {p}kg_sources(id), origin TEXT NOT NULL, kind TEXT NOT NULL""",
    "kg_edges": """item TEXT NOT NULL REFERENCES {p}kg_items(id) ON DELETE CASCADE,
        skill TEXT NOT NULL REFERENCES {p}kg_skills(id), field TEXT NOT NULL,
        confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1),
        required BOOLEAN, proficiency TEXT, provenance TEXT NOT NULL, PRIMARY KEY(item, skill)""",
}


def project(db, items, pg=False):
    """Replace only generated rows within the caller's transaction."""
    p = "career_rag." if pg else ""
    marker = "%s" if pg else "?"
    from .programs import rebuild
    graph = SkillGraph(items)
    for table, fields in TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {p}{table} ({fields.format(p=p)})")
    db.execute(f"CREATE INDEX IF NOT EXISTS kg_skill_lookup ON {p}kg_edges(skill,item)")
    db.execute(f"CREATE INDEX IF NOT EXISTS kg_source_lookup ON {p}kg_items(source_id,kind)")
    for table in reversed(TABLES):
        db.execute(f"DELETE FROM {p}{table}")

    def insert(table, n, rows):
        cursor = db.cursor()
        try:
            cursor.executemany(f"INSERT INTO {p}{table} VALUES ({','.join([marker]*n)})", list(rows))
        finally:
            cursor.close()

    now = datetime.now(timezone.utc).isoformat()
    used = {source_id(i) for i in items}
    insert("kg_sources", 6, ((s.key, s.access, s.address, s.status, s.terms,
                              now if s.key in used else None) for s in SOURCES))
    insert("kg_skills", 3, ((k, v[1], v[0]) for k, v in TERMS.items()))
    insert("kg_aliases", 2, ALIASES.items())
    insert("kg_requires", 2, PREREQUISITES.items())
    insert("kg_items", 4, ((i.id, source_id(i), i.source, i.type) for i in items))
    insert("kg_edges", 7, ((ref, e.skill, e.field, e.confidence, e.required, e.level, "rule-v1")
                           for ref, edges in graph.edges.items() for e in edges.values()))
    rebuild(db, pg)


def migrate(db, pg=False, down=False):
    p = "career_rag." if pg else ""
    if pg:
        db.execute("LOCK TABLE career_rag.catalog IN SHARE ROW EXCLUSIVE MODE")
    if down:
        db.execute(f"DROP TABLE IF EXISTS {p}kg_resource_skills")
        db.execute(f"DROP VIEW IF EXISTS {p}kg_program_paths")
        db.execute(f"DROP TABLE IF EXISTS {p}kg_program_topics")
        for table in reversed(TABLES):
            db.execute(f"DROP TABLE IF EXISTS {p}{table}")
        return
    rows = db.execute(f"SELECT id,item FROM {p}catalog").fetchall()
    items = [Item.model_validate(raw) if pg else Item.model_validate_json(raw) for _, raw in rows]
    if not items or any(item.id != row[0] for item, row in zip(items, rows)):
        raise ValueError("Catalog empty or inconsistent IDs")
    project(db, items, pg)
    return {table: db.execute(f"SELECT count(*) FROM {p}{table}").fetchone()[0] for table in TABLES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["up", "down"])
    parser.add_argument("--db", type=Path)
    args = parser.parse_args()
    down = args.action == "down"
    storage = os.getenv("CAREER_CATALOG_STORAGE", "sqlite")
    if storage == "pangolin" and not args.db:
        from .pangolin import connect
        with connect() as db:
            result = migrate(db, True, down)
    elif storage == "sqlite" or args.db:
        path = args.db or Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB))
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=rw", uri=True)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            result = migrate(db, down=down)
    else:
        parser.error("Unknown catalog storage")
    print(result or "Graph removed")


if __name__ == "__main__":
    main()
