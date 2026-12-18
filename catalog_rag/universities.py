"""Manual import of public higher education registers and curriculum links."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
import re
from urllib.parse import urljoin, urlsplit
from urllib.request import Request

from .external import UNIVERSITIES
from .knowledge import public_get
from .programs import connection, rebuild

PAGES = {
    "hse": "https://www.hse.ru/sveden/education/91eee6fe-394c-4c51-8b6d-1785f544ffa2/",
    "spbu": "https://spbu.ru/sveden/education",
    "spbstu": "https://www.spbstu.ru/sveden/education/",
    "ssau": "https://ssau.ru/sveden/education/eduop",
    "misis": "https://misis.ru/sveden/education/eduop/",
    "rudn": "https://www.rudn.ru/sveden/education/eduop/",
    "mephi": "https://admission.mephi.ru/admission/baccalaureate-and-specialty/education/programs",
    "msu": "https://cs.msu.ru/education/bachelors",
    "nsu": "https://education.nsu.ru/information-technologies",
    "urfu": "https://programs.edu.urfu.ru/ru/",
}


EXTRA = {
    "msu": ["https://pk.cs.msu.ru/mag_programs"],
    "mephi": ["https://admission.mephi.ru/admission/magistracy/education/programs"],
    "nsu": ["https://education.nsu.ru/ai", "https://education.nsu.ru/tipi"],
}


def text(node):
    return " ".join(node.text_content().split())


def safe_link(key, href):
    if not href or href.startswith("#"):
        return None
    url = urljoin(PAGES[key], href.strip())
    parsed = urlsplit(url)
    domain = key + ".ru"
    if (parsed.scheme == "https" and re.fullmatch(r"[\w.-]+", parsed.netloc, re.ASCII)
            and (parsed.netloc == domain or parsed.netloc.endswith("."+domain))):
        return url


def program(key, code, name, profile, level, form, links, subjects=()):
    plans = sorted({url for link in links if (url := safe_link(key, link))})
    if not plans or not re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{1,2}", code) or not name or not level:
        return None
    fields = (code, name, profile or name, level, form)
    ref = sha256("\n".join(fields).casefold().encode()).hexdigest()[:24]
    return (key+":"+ref, key, ref, *fields, "", UNIVERSITIES[key][0], plans, PAGES[key], dict(subjects))


def register(key, doc):
    # Carry cells only for the declared rowspan in the same table.
    for table in doc.xpath("//table"):
        pending = {}
        for tr in table.xpath("./tr|./tbody/tr"):
            cells = {k: v for k, (v, n) in pending.items()}
            pending = {k: (v, n-1) for k, (v, n) in pending.items() if n > 1}
            for td in tr.xpath("./td[@itemprop]"):
                field = td.get("itemprop")
                if field not in {"eduCode","eduName","eduLevel","eduForm","eduProf"}:
                    continue
                cells[field] = text(td)
                span = int(td.get("rowspan", "1"))
                if span > 1:
                    pending[field] = (cells[field], span-1)
            if "eduCode" not in cells:
                continue
            links = tr.xpath('.//*[@itemprop="educationPlan"]/descendant-or-self::a/@href')
            if links:
                subjects = {}
                if key == "misis":
                    for a in tr.xpath('.//*[@itemprop="educationRpd"]//a[@href]'):
                        label = text(a)
                        url = safe_link(key, a.get("href"))
                        if (url and re.fullmatch(r"[А-Яа-яЁёA-Za-z][\w (),.:+–/-]{3,125}", label)
                                and not re.search(r"план|\.pdf|рпд|архив|практик|программы дисциплин|аттестаци", label, re.I)):
                            subjects[label] = url
                yield program(key, *(cells.get(k, "") for k in
                    ("eduCode","eduName","eduProf","eduLevel","eduForm")), links, subjects)


def parse(key, body):
    from lxml.html import fromstring
    if b"</html>" not in body.lower():
        raise ValueError("Incomplete page: "+key)
    doc = fromstring(body.decode("utf-8-sig"))
    if key == "urfu":
        for tr in doc.xpath("//tr[count(td)=5]"):
            cells = tr.xpath("./td")
            code, _, name = text(cells[2]).partition(" ")
            links = [u for u in cells[1].xpath(".//a/@href") if re.fullmatch(r"/ru/[0-9]+/", u)]
            if links:
                yield program(key, code, name, text(cells[1]), text(cells[4]), "", links)
    elif key == "msu":
        for a in doc.xpath('//a[contains(@href, "rabochiy_plan_")]'):
            code = {"pmi":"01.03.02", "fiit":"02.03.02"}.get(a.get("href").split("_")[-1].split(".")[0])
            if code and text(a).startswith("«"):
                yield program(key, code, text(a).strip("«»"), "", "Бакалавриат", "", [a.get("href")])
    elif key == "nsu":
        content = text(doc)
        for profile in ("Программная инженерия и компьютерные науки", "Компьютерные науки и системотехника"):
            if profile.upper() in content.upper() and "09.03.01" in content:
                yield program(key, "09.03.01", "Информатика и вычислительная техника", profile,
                              "Бакалавриат", "", [PAGES[key]+"#rec294387362"])
    elif key == "mephi":
        for card in doc.xpath('//div[@class="program-card"]'):
            code = text(card.find('.//span[@class="program-code"]'))
            name = text(card.find('.//h3[@class="program-title"]'))
            for case in card.xpath('.//div[@class="profile-item"]'):
                links = case.xpath('.//a[@class="btn-plan"]/@href')
                if links:
                    yield program(key, code, name, text(case.find('.//*[@class="profile-name"]')),
                                  "Бакалавриат" if ".03." in code else "Специалитет", "", links)
    else:
        yield from register(key, doc)


def download(key, url=None):
    req = Request(url or PAGES[key], headers={"Accept-Encoding":"gzip"})
    with public_get(req, timeout=100) as resp:
        if not safe_link(key, resp.url):
            raise ValueError("Unexpected university redirect")
        stream = gzip.GzipFile(fileobj=resp) if resp.headers.get("Content-Encoding") == "gzip" else resp
        data = stream.read(64000001)
        if len(data) > 64000000:
            raise ValueError("Oversized register")
        return data


def additional(key, body):
    from lxml.html import fromstring
    if b"</html>" not in body.lower():
        raise ValueError("Incomplete page: "+key)
    doc = fromstring(body.decode("utf-8-sig"))
    if key == "msu":
        for li in doc.xpath('//li[contains(.,"темы собеседования")]'):
            links = li.xpath('.//a[contains(.,"описание образовательной")]/@href')
            if links and li.text:
                yield program(key, "01.04.02", "Прикладная математика и информатика",
                              li.text.strip().rstrip("(").strip(), "Магистратура", "", links)
    elif key == "mephi":
        for ul in doc.xpath("//ul"):
            heading = ul.getprevious()
            if heading is None:
                continue
            m = re.match(r"Направление (\d\d\.04\.\d\d)\s+(.+)", text(heading))
            if m:
                for li in ul.xpath("./li"):
                    links = li.xpath('.//a[contains(@href,"mephi.ru/")]/@href')
                    if links:
                        yield program(key, m[1], m[2], text(li), "Магистратура", "", links)
    elif key == "nsu":
        m = re.search(r'по направлению (\d\d\.03\.\d\d) «([^»]+)» по профилю', text(doc))
        if m:
            links = [a.get("href") for a in doc.xpath("//a") if "учебный план" in text(a).lower()]
            yield program(key, m[1], m[2], text(doc.find(".//title")), "Бакалавриат", "", links)


def collect(key, body, extra=()):
    records = {}
    items = list(parse(key, body))
    for raw in extra:
        more = [row for row in additional(key, raw) if row]
        if not more:
            raise ValueError("Empty supplemental register: "+key)
        items.extend(more)
    for row in items:
        if row:
            old = records.setdefault(row[0], row)
            old[12].update(row[12])
            old[10][:] = sorted(set(old[10]+row[10]))
    if not records:
        raise ValueError("No programs: "+key)
    return list(records.values())


def publish(db, pg, batches, allow_shrink=False):
    p, mark = ("career_rag.", "%s") if pg else ("", "?")
    if pg:
        db.execute("LOCK TABLE career_rag.catalog IN SHARE ROW EXCLUSIVE MODE")
    elif not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    now = datetime.now(timezone.utc).isoformat()
    for key, rows in batches.items():
        if key not in PAGES or not rows or any(row[1] != key for row in rows):
            raise ValueError("Invalid batch")
        previous = db.execute(f"SELECT plans_json FROM {p}edu_programs WHERE active=1 AND source={mark}",
                              (key,)).fetchall()
        reduced = (len(previous) > len(rows) or
                   sum(len(json.loads(r[0])) for r in previous) > sum(len(r[10]) for r in rows))
        if reduced and not allow_shrink:
            raise ValueError("Review smaller register: "+key)
        db.execute(f"UPDATE {p}edu_programs SET active=0 WHERE source={mark}", (key,))
        with closing(db.cursor()) as cur:
            cur.executemany(f"""INSERT INTO {p}edu_programs VALUES ({','.join([mark]*14)})
                ON CONFLICT(id) DO UPDATE SET plans_json=excluded.plans_json, url=excluded.url,
                fetched_at=excluded.fetched_at, active=1""",
                [(*r[:10], json.dumps(r[10], ensure_ascii=False), r[11], now, 1) for r in rows])
            if key == "misis":
                subjects = [(r[0]+":"+sha256(label.encode()).hexdigest()[:20], key, label, url,
                             None, json.dumps({"program":r[0]}), now)
                            for r in rows for label, url in r[12].items()]
                old = db.execute(f"SELECT count(*) FROM {p}edu_resources WHERE source='misis'").fetchone()[0]
                if not subjects or (old > len(subjects) and not allow_shrink):
                    raise ValueError("Missing subject names")
                db.execute(f"DELETE FROM {p}edu_resources WHERE source='misis'")
                cur.executemany(f"INSERT INTO {p}edu_resources VALUES ({','.join([mark]*7)})", subjects)
    rebuild(db, pg)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--university", choices=PAGES, action="append")
    cli.add_argument("--allow-shrink", action="store_true")
    cli.add_argument("--dry-run", action="store_true")
    args = cli.parse_args()
    batches = {}
    for key in args.university or PAGES:
        rows = collect(key, download(key), (download(key, u) for u in EXTRA.get(key, [])))
        batches[key] = rows
        print(key, len(rows), "programs,", sum(len(r[10]) for r in rows), "links")
    if not args.dry_run:
        with connection() as conn:
            publish(*conn, batches, args.allow_shrink)



def browse(role, university="", query="", offset=0):
    """Match explicit topics only. Other profiles remain available in the directory."""
    from .skills import skills, TERMS
    keys = skills(role.title+" "+role.hard)
    with connection(readonly=True) as (db, pg):
        p, mark = ("career_rag.", "%s") if pg else ("", "?")
        where = "active=1 AND source<>'leti'"
        counts = {k: n for k, n in db.execute(
            f"SELECT source,count(*) FROM {p}edu_programs WHERE {where} GROUP BY source") if k in PAGES}
        params = ()
        if university:
            where += " AND source="+mark
            params = (university,)
        matches = {}
        if keys:
            slots = ",".join([mark]*len(keys))
            for ref, key in db.execute(f"SELECT program,skill FROM {p}kg_program_topics WHERE skill IN ({slots})", tuple(keys)):
                matches.setdefault(ref, []).append(TERMS[key][1])
        rows = db.execute(f"""SELECT id,source,code,specialty,profile,level_name,study_form
                              FROM {p}edu_programs WHERE {where} ORDER BY code,profile,id""", params)
        found = [r for r in rows if r[1] in counts and query.casefold().strip() in " ".join(r[2:]).casefold()]
        found.sort(key=lambda r: -len(matches.get(r[0], [])))
        results = []
        for ref, key, code, name, profile, level, form in found[offset:offset+6]:
            raw = db.execute(f"SELECT plans_json FROM {p}edu_programs WHERE id={mark}", (ref,)).fetchone()[0]
            plans = [url for url in json.loads(raw) if safe_link(key, url) == url]
            subjects = []
            if key == "misis":
                subjects = [label for label, in db.execute(
                    f"SELECT title FROM {p}edu_resources WHERE id LIKE {mark} ORDER BY title", (ref+":%",))]
            source = PAGES[key]
            if key in ("mephi","msu") and level == "Магистратура":
                source = EXTRA[key][0]
            if key == "nsu" and plans and "#" not in plans[0]:
                source = EXTRA[key][0 if code == "09.03.03" else 1]
            results.append(dict(id=ref, university=UNIVERSITIES[key][0], code=code, specialty=name,
                                profile=profile, level=level, form=form, source=source,
                                topics=sorted(matches.get(ref, [])), plans=plans, subjects=subjects))
    return dict(universities={k: UNIVERSITIES[k][0] for k in sorted(counts)}, total=len(found), items=results)


if __name__ == "__main__":
    main()
