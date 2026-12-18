"""Import public LETI program metadata atomically; never change the Sber snapshot."""
import argparse
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .knowledge import Candidate, LetiPrograms
from .skills import skills
from .storage import DEFAULT_DB


class Named(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=500)


class Department(Named):
    faculty: Named


class Program(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True)
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,300}$")
    cipher: str = Field(pattern=r"^\d{2}\.\d{2}\.\d{2}$")
    specialty: str = Field(min_length=1, max_length=500)
    profile: str = Field(min_length=1, max_length=500)
    studyForm: Named
    studyLevel: Named
    department: Department
    planIds: list[int] = Field(min_length=1)


@contextmanager
def connection(*, readonly=False):
    storage = os.getenv("CAREER_CATALOG_STORAGE", "sqlite")
    if storage == "pangolin":
        from .pangolin import connect
        with connect() as db:
            yield db, True
    elif storage == "sqlite":
        path = Path(os.getenv("CAREER_CATALOG_DB", DEFAULT_DB))
        mode = "ro" if readonly else "rw"
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode="+mode, uri=True)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db, False
    else:
        raise ValueError("Unknown storage")


def schema(db, p):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}edu_programs (
        id TEXT PRIMARY KEY, source TEXT NOT NULL, external_id TEXT NOT NULL,
        code TEXT NOT NULL, specialty TEXT NOT NULL, profile TEXT NOT NULL,
        level_name TEXT NOT NULL, study_form TEXT NOT NULL, department TEXT NOT NULL,
        faculty TEXT NOT NULL, plans_json TEXT NOT NULL, url TEXT NOT NULL,
        fetched_at TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)),
        UNIQUE(source,external_id))""")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}kg_program_topics (
        program TEXT REFERENCES {p}edu_programs(id) ON DELETE CASCADE,
        skill TEXT REFERENCES {p}kg_skills(id) ON DELETE CASCADE,
        evidence TEXT NOT NULL, PRIMARY KEY(program,skill))""")
    db.execute(f"CREATE INDEX IF NOT EXISTS kg_topic_idx ON {p}kg_program_topics(skill,program)")


def rebuild(db, pg=False):
    from .education import rebuild_resources
    p = "career_rag." if pg else ""
    schema(db, p)
    rebuild_resources(db, pg)
    db.execute(f"""CREATE VIEW IF NOT EXISTS {p}kg_program_paths AS
        SELECT t.program, t.skill, a.item AS role_id, b.item AS material_id,
               t.evidence, a.field AS role_field, b.field AS material_field
        FROM {p}kg_program_topics t
        JOIN {p}kg_edges a ON a.skill=t.skill
        JOIN {p}kg_items r ON r.id=a.item AND r.kind='role' AND r.source_id='sber-roles'
        JOIN {p}kg_edges b ON b.skill=t.skill
        JOIN {p}kg_items m ON m.id=b.item AND m.kind IN ('article','course','other','test')
             AND m.source_id='sber-content'""")
    db.execute(f"DELETE FROM {p}kg_program_topics")
    rows = db.execute(f"SELECT id,specialty,profile FROM {p}edu_programs WHERE active=1").fetchall()
    values = []
    for ref, name, profile in rows:
        direct = skills(profile)
        for key in direct | skills(name):
            values.append((ref, key, "profile" if key in direct else "specialty"))
    # Link named subjects only when the importer supplied an explicit program ID.
    seen = {(ref, key) for ref, key, _ in values}
    active = {ref for ref, _, _ in rows}
    for details, key in db.execute(f"""SELECT r.details,g.skill FROM {p}edu_resources r
           JOIN {p}kg_resource_skills g ON g.resource=r.id WHERE r.source='misis'"""):
        ref = json.loads(details)["program"]
        if ref not in active:
            continue
        if (ref, key) not in seen:
            values.append((ref, key, "discipline"))
            seen.add((ref, key))
    placeholder = "%s,%s,%s" if pg else "?,?,?"
    with closing(db.cursor()) as cursor:
        cursor.executemany(f"INSERT INTO {p}kg_program_topics VALUES ({placeholder})", values)
    db.execute(f"""UPDATE {p}kg_sources SET synced_at=(
        SELECT MAX(fetched_at) FROM {p}edu_programs WHERE source='leti') WHERE id='leti'""")
    db.execute(f"""UPDATE {p}kg_sources SET synced_at=(
        SELECT MAX(fetched_at) FROM {p}edu_programs WHERE source<>'leti') WHERE id='universities'""")


def sync(db, rows, pg=False, *, allow_shrink=False):
    programs = [Program.model_validate(r) for r in rows]
    if not programs or len({r.id for r in programs}) != len(programs):
        raise ValueError("Empty or duplicate program list")
    p = "career_rag." if pg else ""
    if pg:
        db.execute("LOCK TABLE career_rag.catalog IN SHARE ROW EXCLUSIVE MODE")
    elif not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    schema(db, p)
    # Refuse a stale dictionary instead of silently dropping new concepts.
    from .skills import TERMS
    if {r[0] for r in db.execute(f"SELECT id FROM {p}kg_skills")} != set(TERMS):
        raise ValueError("Run catalog_rag.knowledge_db up before importing")
    current = db.execute(f"SELECT count(*) FROM {p}edu_programs WHERE active=1 AND source='leti'").fetchone()[0]
    if len(programs) < current and not allow_shrink:
        raise ValueError("Smaller snapshot; review before using --allow-shrink")
    now = datetime.now(timezone.utc).isoformat()
    db.execute(f"UPDATE {p}edu_programs SET active=0 WHERE source='leti'")
    fields = "code specialty profile level_name study_form department faculty plans_json url fetched_at active"
    updates = ",".join(f"{k}=excluded.{k}" for k in fields.split())
    params = ",".join(["%s" if pg else "?"]*14)
    with closing(db.cursor()) as cursor:
        cursor.executemany(f"""INSERT INTO {p}edu_programs VALUES ({params})
            ON CONFLICT(id) DO UPDATE SET {updates}""", [
            ("leti:"+r.id, "leti", r.id, r.cipher, r.specialty, r.profile, r.studyLevel.title,
             r.studyForm.title, r.department.title, r.department.faculty.title,
             json.dumps(sorted(set(r.planIds))), LetiPrograms.endpoint, now, 1)
            for r in programs])
    rebuild(db, pg)
    return len(programs)


class LocalPrograms:
    offline = True
    kind = "program"

    def __init__(self, source="leti"):
        if source not in {"leti", "universities"}:
            raise ValueError("Unsupported program source")
        self.key = source

    def paths(self, role_id):
        """Review candidates only. A common topic does not prove teaching outcomes."""
        with connection(readonly=True) as (db, pg):
            p = "career_rag." if pg else ""
            mark = "%s" if pg else "?"
            return db.execute(f"""SELECT program, skill, material_id FROM {p}kg_program_paths
                WHERE role_id={mark} AND role_field IN ('hard','title')
                AND material_field='title' AND evidence='profile'
                ORDER BY program,skill,material_id""", (role_id,)).fetchall()

    def search(self, skill_ids, limit):
        if not skill_ids or limit < 1:
            return []
        with connection(readonly=True) as (db, pg):
            p = "career_rag." if pg else ""
            mark = "%s" if pg else "?"
            params = ",".join([mark]*len(skill_ids))
            op = "=" if self.key == "leti" else "<>"
            rows = db.execute(f"""SELECT e.id,e.faculty,e.external_id,e.specialty,e.profile,e.level_name,e.study_form,e.url
                FROM {p}edu_programs e JOIN {p}kg_program_topics t ON t.program=e.id
                WHERE e.active=1 AND e.source{op}'leti' AND t.evidence<>'discipline' AND t.skill IN ({params})
                GROUP BY e.id,e.faculty,e.external_id,e.specialty,e.profile,e.level_name,e.study_form,e.url
                ORDER BY count(*) DESC,e.id LIMIT {mark}""", (*sorted(skill_ids), limit)).fetchall()
        return [Candidate(self.key, ref if self.key == "leti" else uid,
                          ("" if self.key == "leti" else university+" · ")+f"{name} — {profile} ({level}, {form})", url, self.kind)
                for uid, university, ref, name, profile, level, form, url in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-shrink", action="store_true")
    args = parser.parse_args()
    rows = LetiPrograms().fetch()
    with connection() as (db, pg):
        count = sync(db, rows, pg, allow_shrink=args.allow_shrink)
    print("LETI active:", count)


if __name__ == "__main__":
    main()
