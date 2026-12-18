"""Attach local learning evidence to a turn without changing the Sber index."""
import json
import re

from .education import Resources
from .knowledge import Knowledge
from .programs import connection
from .skills import TERMS, skills, PREREQUISITES


def course_card(ref):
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


def routes(catalog, roles, profile, query):
    """Build one branch per missing skill, preserving prerequisite order."""
    service = Knowledge(catalog, [Resources("stepik"), Resources("leti")])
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
                if c.kind == "course" and "course" not in branch:
                    card = course_card("stepik-"+c.external_id)
                    if card and card["title"] == c.title:
                        branch["course"] = card
                elif c.kind == "discipline" and "discipline" not in branch:
                    branch["discipline"] = c.title
            # Incidental mentions in a long article aren't enough to recommend it.
            branch["materials"] = [c for c in resources.cards
                                   if catalog.graph.edges[c["id"]][key].field != "description"][:2]
            rows.append(branch)
        # Prioritise explicit interests and actionable resources, respecting prerequisites.
        rows.sort(key=lambda b: (b["key"] not in focus, "course" not in b,
                                 "discipline" not in b, not b["materials"]))
        by_key = {b["key"]: b for b in rows}
        ordered = catalog.graph.learning_order(by_key, {v for v in PREREQUISITES.values() if v not in by_key})
        result[ref] = [by_key[k] for k in ordered]
    return result
