"""Public metadata only. Fetching happens outside database transactions."""
import argparse
from contextlib import closing
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode

from .knowledge import public_get
from .programs import connection
from .skills import skills

PLAN = "https://digital.etu.ru/trajectories/api/integrations/data-access/plan/"
COURSES = "https://stepik.org/api/courses?"
# Editorial seed list. Keep only public, active, non-archived courses returned by Stepik.
SEEDS = (67, 76, 4852, 58852, 68343, 63054, 512, 217, 73, 575, 187, 551,
         154, 7, 125, 129, 127, 95, 16243, 3206, 3145, 63085, 100707, 153849,
         289205, 286485, 263038, 296888, 294834, 253174, 150, 310982, 275620)


def fetch(url):
    with public_get(url, timeout=12) as response:
        body = response.read(5_000_001)
    if len(body) > 5_000_000:
        raise ValueError("Response too large")
    return json.loads(body)


def title(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 600:
        raise ValueError("Invalid title")
    return " ".join(value.split())


def subjects(data, plan_id):
    if data["plan"]["id"] != plan_id:
        raise ValueError("Wrong plan")
    rows = {}
    for row in data["planStrings"]:
        if row["type"] != "subject" or row["planId"] != plan_id:
            continue
        if type(row["id"]) is not int or row["id"] in rows:
            raise ValueError("Invalid plan entry")
        rows[row["id"]] = dict(ref=row["id"], title=title(row["subject"]),
                               code=row.get("code"), year=data["plan"]["studyYear"])
    if not rows:
        raise ValueError("No subjects")
    return list(rows.values())


def plans():
    with connection(readonly=True) as (db, pg):
        prefix = "career_rag." if pg else ""
        rows = db.execute(f"SELECT plans_json FROM {prefix}edu_programs WHERE active=1 AND source='leti'")
        return sorted({n for row in rows for n in json.loads(row[0]) if type(n) is int and n > 0})


def download(folder, refresh=False):
    folder.mkdir(parents=True, exist_ok=True)
    errors = []
    for n in plans():
        path = folder / f"{n}.json"
        if path.exists() and not refresh:
            continue
        try:
            rows = subjects(fetch(PLAN+str(n)), n)
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf8")
            temp.replace(path)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            print(n, str(exc)[:120], flush=True)
            errors.append(n)
            if isinstance(exc, HTTPError) and exc.code in (401, 403, 429):
                raise
        time.sleep(.35)
    if errors:
        raise ValueError(f"Failed plans: {errors}")


def stepik(ids):
    result = {}
    for start in range(0, len(ids), 12):
        batch = ids[start:start+12]
        data = fetch(COURSES+urlencode({"ids[]": batch}, doseq=True))
        if data["meta"]["has_next"]:
            raise ValueError("Incomplete Stepik response")
        for row in data["courses"]:
            ref = row["id"]
            if type(ref) is not int or ref not in batch or ref in result:
                raise ValueError("Unexpected Stepik ID")
            if (row["is_public"] is True and row["is_active"] is True
                    and row["is_archived"] is False and row["lessons_count"] > 0):
                result[ref] = dict(ref=ref, title=title(row["title"]),
                                   paid=row.get("is_paid"), lessons=row["lessons_count"],
                                   updated=row.get("update_date"))
        time.sleep(.4)
    if not result:
        raise ValueError("No eligible Stepik courses")
    return list(result.values())


def rebuild_resources(db, pg):
    p = "career_rag." if pg else ""
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}edu_resources (
        id TEXT PRIMARY KEY, source TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL,
        plan_id INTEGER, details TEXT NOT NULL, fetched_at TEXT NOT NULL)""")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}kg_resource_skills (
        resource TEXT REFERENCES {p}edu_resources(id) ON DELETE CASCADE,
        skill TEXT REFERENCES {p}kg_skills(id) ON DELETE CASCADE,
        PRIMARY KEY(resource,skill))""")
    db.execute(f"CREATE INDEX IF NOT EXISTS kg_resource_idx ON {p}kg_resource_skills(skill,resource)")
    db.execute(f"DELETE FROM {p}kg_resource_skills")
    current = db.execute(f"SELECT plans_json FROM {p}edu_programs WHERE active=1 AND source='leti'")
    active = {n for row in current for n in json.loads(row[0])}
    rows = db.execute(f"SELECT id,title,plan_id FROM {p}edu_resources WHERE source<>'trudvsem'").fetchall()
    # Repeated subjects across cohorts share the same title and skill evidence.
    matches = {text: skills(text) for text in {row[1] for row in rows}}
    params = "%s,%s" if pg else "?,?"
    with closing(db.cursor()) as c:
        c.executemany(f"INSERT INTO {p}kg_resource_skills VALUES ({params})",
                      [(ref, key) for ref, text, plan in rows if plan is None or plan in active
                       for key in matches[text]])
    db.execute(f"""UPDATE {p}kg_sources SET synced_at=(
        SELECT MAX(fetched_at) FROM {p}edu_resources WHERE source=kg_sources.id)
        WHERE id IN ('stepik','openedu','trudvsem')""")


def publish(db, pg, source, groups, *, allow_shrink=False):
    """Publish one complete source snapshot. Any failure rolls back with the caller."""
    if source not in ("stepik", "leti") or not groups or not all(groups.values()):
        raise ValueError("Missing or empty groups")
    p = "career_rag." if pg else ""
    param = "%s" if pg else "?"
    if pg:
        db.execute("LOCK TABLE career_rag.catalog IN SHARE ROW EXCLUSIVE MODE")
    elif not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    if source == "leti":
        current = db.execute(f"SELECT plans_json FROM {p}edu_programs WHERE active=1 AND source='leti'")
        if set(groups) != {n for row in current for n in json.loads(row[0])}:
            raise ValueError("Incomplete plan snapshot")
    now = datetime.now(timezone.utc).isoformat()
    data = []
    for plan, rows in groups.items():
        for row in rows:
            ref = row["ref"]
            if type(ref) is not int or ref < 1:
                raise ValueError("Invalid resource ID")
            if source == "leti":
                key, url = f"leti:{plan}:{ref}", PLAN+str(plan)
            else:
                key, url = f"stepik:{ref}", f"https://stepik.org/course/{ref}/promo"
            data.append((key, source, title(row["title"]), url, plan,
                         json.dumps(row, ensure_ascii=False), now))
    condition = f"FROM {p}edu_resources WHERE source={param}"
    old = db.execute("SELECT count(*) "+condition, (source,)).fetchone()[0]
    if len(data) < old and not allow_shrink:
        raise ValueError("Smaller resource snapshot; review --allow-shrink")
    db.execute("DELETE "+condition, (source,))
    with closing(db.cursor()) as c:
        c.executemany(f"INSERT INTO {p}edu_resources VALUES ({','.join([param]*7)})", data)
    rebuild_resources(db, pg)
    return len(data)


class Resources:
    offline = True

    def __init__(self, source):
        self.key = source
        self.kind = {"leti": "discipline", "stepik": "course", "openedu": "course"}[source]

    def search(self, skill_ids, limit):
        from .knowledge import Candidate
        if not skill_ids or limit <= 0:
            return []
        with connection(readonly=True) as (db, pg):
            p = "career_rag." if pg else ""
            mark = "%s" if pg else "?"
            params = ",".join([mark]*len(skill_ids))
            rows = db.execute(f"""SELECT r.id,r.title,r.url,r.details,r.fetched_at FROM {p}edu_resources r
                JOIN {p}kg_resource_skills g ON r.id=g.resource
                WHERE r.source={mark} AND g.skill IN ({params})
                GROUP BY r.id,r.title,r.url,r.details,r.fetched_at
                ORDER BY count(*) DESC, length(r.title), r.title, r.plan_id DESC, r.id""",
                (self.key, *sorted(skill_ids))).fetchall()
        found = {}
        for ref, label, url, details, checked in rows:
            if self.key == "openedu":
                from .external import fresh
                if not fresh(checked, 30) or json.loads(details)["status"] != "open":
                    continue
            paid = json.loads(details).get("paid") if self.kind == "course" else None
            found.setdefault(label.casefold(), Candidate(self.key, ref.split(":", 1)[1],
                                                         label, url, self.kind, paid))
            if len(found) >= limit:
                break
        return list(found.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["stepik", "leti"])
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--allow-shrink", action="store_true")
    parser.add_argument("--courses", type=int, nargs="+", default=SEEDS)
    args = parser.parse_args()
    if args.source == "leti":
        folder = Path(__file__).parent / ".local" / "subjects"
        download(folder, args.refresh)
        groups = {n: json.loads((folder / f"{n}.json").read_text(encoding="utf8")) for n in plans()}
    else:
        groups = {None: stepik(args.courses)}
    with connection() as (db, pg):
        print(args.source, publish(db, pg, args.source, groups, allow_shrink=args.allow_shrink))


if __name__ == "__main__":
    main()
