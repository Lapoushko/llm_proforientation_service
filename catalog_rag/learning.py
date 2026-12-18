"""Attach local learning evidence to a turn without changing the Sber index."""
import json
import re

from .education import Resources
from .knowledge import Knowledge
from .programs import connection
from .skills import TERMS, skills, PREREQUISITES


def course_card(ref):
    if re.fullmatch(r"openedu-[a-f0-9]{20}", ref):
        from .external import UNIVERSITIES, fresh
        with connection(readonly=True) as (db, pg):
            p, mark = ("career_rag.", "%s") if pg else ("", "?")
            row = db.execute(f"SELECT title,url,details,fetched_at FROM {p}edu_resources "
                             f"WHERE source='openedu' AND id={mark}", (ref.replace("-", ":"),)).fetchone()
        if not row or not fresh(row[3], 30):
            return None
        info = json.loads(row[2])
        uni = info["uni"]
        if info["status"] != "open" or uni not in UNIVERSITIES:
            return None
        if not re.fullmatch(r"https://openedu\.ru/course/"+uni+r"/[A-Za-z0-9_]+/", row[1]):
            return None
        name = UNIVERSITIES[uni][0]
        return dict(id=ref, title=name+" · "+row[0], type="course", source="OpenEdu",
                    description="Открытое образование · условия на сайте. "+row[0],
                    link_kind="platform", url=row[1])
    if not re.fullmatch(r"stepik-[1-9][0-9]{0,15}", ref):
        return None
    number = ref[7:]
    with connection(readonly=True) as (db, pg):
        prefix, mark = ("career_rag.", "%s") if pg else ("", "?")
        row = db.execute(f"SELECT title,details FROM {prefix}edu_resources "
                         f"WHERE source='stepik' AND id={mark}", ("stepik:"+number,)).fetchone()
    if not row:
        return None
    details = json.loads(row[1])
    cost = {True: "платный", False: "бесплатный"}.get(details.get("paid"), "условия на сайте")
    return dict(id=ref, title=row[0], type="course", source="Stepik",
                description=f"Stepik · {cost}. {row[0]}", link_kind="platform",
                url=f"https://stepik.org/course/{number}/promo")


# Curated links for skills that cannot be inferred reliably from overlapping words.
# Resolve only against the current catalog. Missing materials never become synthetic links.
ROLE_READINGS = {
    "Клиентский менеджер-стажер": ("client", "Работа с клиентами", "Портфель клиента"),
    "Стажер Клиентский менеджер": ("client", "Работа с клиентами", "Передача клиента"),
    "Стажер HR": ("onboarding", "Адаптация сотрудников", "Адаптация сотрудников в малом бизнесе"),
    "Стажер Копирайтер": ("storytelling", "Сторителлинг", "Эпоха сторителлинга. Почему истории запоминаются лучше цифр"),
    "Стажер Право": ("law", "Международное право", "Международное право: основы взыскания"),
    "Стажер Кибербезопасность: SOC и реагирование на инциденты":
        ("soc", "Мониторинг угроз", "SOC – операционный центр кибербезопасности"),
    "Стажер Network Security: анализ событий":
        ("detection", "Анализ событий", "Выявление компрометации учетных записей"),
    "Стажер Защита баз данных": ("data-security", "Контроль доступа", "Защита инсайда – дело каждого!"),
}


def routes(catalog, roles, profile, query):
    """Build one branch per missing skill, preserving prerequisite order."""
    service = Knowledge(catalog, [Resources("stepik"), Resources("openedu"), Resources("leti")])
    known = profile.get("skills", [])
    focus = skills(query)
    result = {}
    for role in roles:
        ref = role["id"]
        rows = []
        for step in service.plan(ref, known):
            key, resources = step["skill"], step["resources"]
            branch = dict(key=key, skill=TERMS[key][1], materials=[])
            for c in resources.candidates:
                if key not in skills(c.title):
                    continue
                if c.source == "openedu":
                    card = course_card("openedu-"+c.external_id)
                    if card and card["title"].endswith(" · "+c.title):
                        branch["materials"].append(card)
                elif c.kind == "course" and "course" not in branch:
                    card = course_card("stepik-"+c.external_id)
                    if card and card["title"] == c.title:
                        branch["course"] = card
                elif c.kind == "discipline" and "discipline" not in branch:
                    branch["discipline"] = c.title
            # Incidental mentions in a long article aren't enough to recommend it.
            branch["materials"] += [c for c in resources.cards
                                   if catalog.graph.edges[c["id"]][key].field != "description"][:2]
            rows.append(branch)
        # Prioritise explicit interests and actionable resources, respecting prerequisites.
        rows.sort(key=lambda b: (b["key"] not in focus, "course" not in b,
                                 "discipline" not in b, not b["materials"]))
        by_key = {b["key"]: b for b in rows}
        ordered = catalog.graph.learning_order(by_key, {v for v in PREREQUISITES.values() if v not in by_key})
        result[ref] = [by_key[k] for k in ordered]
        reading = ROLE_READINGS.get(role["title"])
        if reading:
            key, label, prefix = reading
            matches = [item for item in catalog.items.values()
                       if item.type != "role" and item.title.startswith(prefix)]
            if len(matches) == 1 and label.casefold() not in {v.casefold() for v in known}:
                result[ref].insert(0, dict(key=key, skill=label, materials=[matches[0].card()]))
    return result
