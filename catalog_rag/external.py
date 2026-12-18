"""Public metadata import. No chat text is sent to providers."""
import argparse
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode

from .education import rebuild_resources, title
from .knowledge import public_get
from .programs import connection
from .skills import skills

UNIVERSITIES = {
    "urfu": ("УрФУ", "PYAP PYDNN DATAINF DesignBasics PROJ SoftSkills STUPMARK TheorVer PRGRMM CSHARP EFFCOMDIG"),
    "msu": ("МГУ", "SQL MACHINELEARNING FINANCIALMANAGEMENT AI_MEDIA NEURALMARKETING DECMAKINGMETHODS DIGITALECONOMY"),
    "hse": ("НИУ ВШЭ", "PYTHONFORALL MODERNDA BPM PRODMARK PMAIPM RISK STATDA FINTECH STATAN FINMARKAN PYTHON machine_learning_big_data INST_DATASCIENCE big_data_processing"),
    "spbu": ("СПбГУ", "PYTHONBASICS JAVABASICS1 MARKETING BASMACHLEAR MLPROJECT GRAPH_DESIGN HRDIGITAL PSYSTATISTICS"),
    "mephi": ("НИЯУ МИФИ", "mephi_python mephi_python2 mephi_stat_data data_mining mephi_webprogr mephi_011_machinelearning"),
    "misis": ("НИТУ МИСИС", "DBSQL PTHN EXL MLRN INFSYSDESIGN NETABCS PROJECT"),
    "spbstu": ("СПбПУ", "BIGDATA DATAM DATANON FINANALYSIS MARKET WEBDEVEL WEBPYT DIGMARK"),
    "nsu": ("НГУ", "DATA_ANALYSES_1 DATA_ANALYSES_2 GRAPHS Management COMP_LING"),
    "rudn": ("РУДН", "Emotional_intelligence P06_8 jurisprudence_p06_2024"),
    "ssau": ("Самарский университет", "project_management COMMUNICATION Startap PHOTO"),
}
QUERIES = ["Python","SQL","аналитик данных","Java","маркетолог","тестировщик","разработчик","графический дизайнер","бизнес-аналитик","системный аналитик","стажер аналитик","специалист по подбору персонала"]
SNAPSHOT = Path(__file__).with_name("openedu.json")
API = "https://opendata.trudvsem.ru/api/v1/vacancies?"
JOB_URL = re.compile(r"https://trudvsem\.ru/vacancy/card/[\w-]+/([\w-]+)", re.ASCII)


def download(url):
    with public_get(url, timeout=40) as response:
        body = response.read(4_000_001)
    if len(body) > 4_000_000:
        raise ValueError("Oversized response")
    time.sleep(.5)
    return body.decode("utf-8")


def parse_page(text):
    heading = re.search(r"<title>(.*?) - Открытое образование</title>", text, re.S)
    if not heading:
        raise ValueError("Missing course title")
    body = re.sub(r"<(script|style)\b.*?</\1>", "", text, flags=re.S | re.I)
    visible = " ".join(unescape(re.sub("<[^>]*>", " ", body)).split())
    state = "unknown"
    if "запись на курс завершена" in visible.lower():
        state = "closed"
    elif "запись на курс еще не открыта" in visible.lower():
        state = "pending"
    elif "Войти и записаться" in visible:
        state = "open"
    return title(unescape(heading[1])), state


def courses(fetch=download):
    result = []
    for uni, (_, codes) in UNIVERSITIES.items():
        for code in codes.split():
            url = f"https://openedu.ru/course/{uni}/{code}/"
            name, status = parse_page(fetch(url))
            result.append(dict(uni=uni, code=code, title=name, status=status))
    return dict(checked=date.today().isoformat(), courses=result)


def vacancies(fetch=download):
    found = {}
    for query in QUERIES:
        data = json.loads(fetch(API + urlencode(dict(limit=25, text=query))))
        if str(data["status"]) != "200" or not data["results"]["vacancies"]:
            raise ValueError("Missing vacancy batch")
        for obj in data["results"]["vacancies"]:
            v = obj["vacancy"]
            match = JOB_URL.fullmatch(v["vac_url"])
            if not match or match[1] != v["id"]:
                raise ValueError("Invalid vacancy URL")
            # Never retain contacts, personal names, original descriptions or addresses.
            row = dict(title=title(v["job-name"]), url=v["vac_url"],
                       region=title(v["region"]["name"] or "Регион не указан"), salary=v.get("salary") or "",
                       experience=(v.get("requirement") or {}).get("experience"),
                       updated=datetime.fromisoformat(v["date_modify"]).date().isoformat())
            found[v["id"]] = row
    return found


def course_rows(snapshot):
    expected = {(uni, code) for uni, (_, codes) in UNIVERSITIES.items() for code in codes.split()}
    checked = date.fromisoformat(snapshot["checked"])
    if checked > date.today():
        raise ValueError("Future date")
    for row in snapshot["courses"]:
        uni, code = row["uni"], row["code"]
        if (uni, code) not in expected or row["status"] not in {"open","pending","closed","unknown"}:
            raise ValueError("Invalid course")
        expected.remove((uni, code))
        url = f"https://openedu.ru/course/{uni}/{code}/"
        ref = sha256(url.encode()).hexdigest()[:20]
        yield ("openedu:"+ref, "openedu", title(row["title"]), url, None,
               json.dumps(dict(uni=uni, status=row["status"])), checked.isoformat())
    if expected:
        raise ValueError("Incomplete university snapshot")


def publish(db, pg, source, payload, allow_shrink=False):
    """Replace one source atomically inside connection(). Keep the Sber catalog intact."""
    p, mark = ("career_rag.", "%s") if pg else ("", "?")
    now = datetime.now(timezone.utc).isoformat()
    if source == "openedu":
        rows = list(course_rows(payload))
    elif source == "trudvsem":
        rows = [("trudvsem:"+key, source, row["title"], row["url"], None,
                 json.dumps(row, ensure_ascii=False), now) for key, row in payload.items()]
    else:
        raise ValueError("Unknown source")
    if pg:
        db.execute("LOCK TABLE career_rag.catalog IN SHARE ROW EXCLUSIVE MODE")
    elif not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    condition = f"FROM {p}edu_resources WHERE source={mark}"
    old = db.execute("SELECT COUNT(*) "+condition, (source,)).fetchone()[0]
    if not rows or (len(rows) < old and not allow_shrink):
        raise ValueError("Review smaller import before --allow-shrink")
    db.execute("DELETE "+condition, (source,))
    with closing(db.cursor()) as cur:
        cur.executemany(f"INSERT INTO {p}edu_resources VALUES ({','.join([mark]*7)})", rows)
    rebuild_resources(db, pg)
    return len(rows)

# Match the role itself, not every occupation sharing an incidental tool.
ROLE_RULES = [
    (r"data analyst|analytics", r"аналитик\w* данных|data analyst", "06.042"),
    (r"data science", r"data scientist|исследователь данных", "06.042"),
    (r"data engineering", r"data engineer|инженер данных", "06.042"),
    (r"системн\w+ анализ", r"системн\w+ аналитик", "06.022"),
    (r"бизнес.анализ", r"бизнес.аналитик", ""),
    (r"графическ\w+ дизайн", r"графическ\w+ дизайнер", "06.025"),
    (r"ui/ux", r"ui/ux|ux/ui|дизайнер интерфейсов", "06.025"),
    (r"\bqa\b|ручное тестирование", r"тестировщик|\bqa\b", ""),
    (r"маркетолог", r"маркетолог", ""),
    (r"\bhr\b", r"подбору персонала", ""),
    (r"\bpython\b", r"^(?!.*(?:тестиров|\bqa\b)).*\bpython\b", "06.001"),
    (r"\bjava\b", r"\bjava\b", "06.001"),
    (r"javascript", r"\bjavascript\b", "06.001"),
    (r"android", r"\bandroid\b", "06.001"),
    (r"ios", r"\bios\b", "06.001"),
]


def fresh(checked, days):
    return date.today()-timedelta(days=days) <= date.fromisoformat(checked[:10]) <= date.today()


def directory(role):
    """Public catalog data only. Never query a provider during a chat."""
    tags = skills(role.hard+" "+role.soft+" "+role.title)
    from .occupations import ROLES
    pattern, standard = next(((rx, code) for name, rx, code in ROLE_RULES
                              if re.search(name, role.title, re.I)), (None, ""))
    if role.title in ROLES:
        pattern = "^"+re.escape(role.title)+"$"
    university_courses, jobs = [], []
    with connection(readonly=True) as (db, pg):
        p = "career_rag." if pg else ""
        rows = db.execute(f"""SELECT source,title,url,details,fetched_at FROM {p}edu_resources
             WHERE source IN ('openedu','trudvsem') ORDER BY title,id""")
        for source, name, url, raw, checked in rows:
            details = json.loads(raw)
            if source == "openedu":
                if not re.fullmatch(r"https://openedu\.ru/course/[a-z0-9]+/[A-Za-z0-9_]+/", url):
                    continue
                university_courses.append(dict(title=name, url=url, university=UNIVERSITIES[details["uni"]][0],
                    related=bool(tags & skills(name)), checked=checked[:10],
                    status=details["status"] if fresh(checked, 30) else "unknown"))
            elif (pattern and fresh(checked, 7) and JOB_URL.fullmatch(url)
                  and re.search(pattern, name, re.I) and not re.search(
                      r"senior|middle|ведущ|главн|старш|начальник|руководител|технолог-разработчик", name, re.I)
                  and details["experience"] in (0, 1)):
                jobs.append(dict(title=name, url=url, region=details["region"], salary=details["salary"],
                                 experience=details["experience"], updated=details["updated"]))
    jobs.sort(key=lambda j: j["updated"], reverse=True)
    jobs.sort(key=lambda j: j["experience"])
    return dict(courses=university_courses, jobs=jobs[:8], standard=standard)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["openedu", "trudvsem"])
    parser.add_argument("--refresh", action="store_true", help="Recheck the curated OpenEdu pages")
    parser.add_argument("--allow-shrink", action="store_true")
    args = parser.parse_args()
    if args.source == "openedu":
        payload = courses() if args.refresh else json.loads(SNAPSHOT.read_text(encoding="utf8"))
    else:
        payload = vacancies()
    with connection() as (db, pg):
        count = publish(db, pg, args.source, payload, args.allow_shrink)
    print(args.source, count)


if __name__ == "__main__":
    main()
