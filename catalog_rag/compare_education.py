"""Paired offline coverage check. No model, external API or analytics writes."""
from collections import Counter

from . import knowledge_service
from .knowledge import Knowledge
from .programs import LocalPrograms
from .skills import skills


def compare(known=("Python", "Excel")):
    after = knowledge_service()
    before = Knowledge(after.catalog, [LocalPrograms()])
    totals = Counter()
    for role in after.catalog.items.values():
        if role.type != "role":
            continue
        totals["roles"] += 1
        old, new = before.plan(role.id, known), after.plan(role.id, known)
        if [r["skill"] for r in old] != [r["skill"] for r in new]:
            raise ValueError("Different skill sets")
        additions = []
        for a, b in zip(old, new):
            left, right = a["resources"], b["resources"]
            if left.unavailable or right.unavailable or left.cards != right.cards:
                raise ValueError("Check adapters and catalog")
            if any(b["skill"] not in skills(c.title) for c in right.candidates):
                raise ValueError(f"Unrelated suggestion for {b['skill']}")
            totals["steps"] += 1
            kinds = {c.kind for c in right.candidates}
            sources = {c.source for c in right.candidates}
            totals["stepik"] += "stepik" in sources
            totals["openedu"] += "openedu" in sources
            totals["university_program"] += "universities" in sources
            totals["leti_subject"] += "discipline" in kinds
            totals["sber"] += bool(left.cards)
            had = bool(left.cards or left.candidates)
            has = bool(right.cards or right.candidates)
            totals["sber_or_course"] += bool(left.cards or "course" in kinds)
            totals["new_with_course"] += not had and "course" in kinds
            totals["new_subject_only"] += not had and kinds == {"discipline"}
            totals["before"] += had
            totals["after"] += has
            totals["lost"] += had and not has
            if has and not had:
                additions.append(b["skill"])
        if additions:
            print(role.title, ", ".join(additions))
            totals["improved_roles"] += 1
    return dict(totals)


if __name__ == "__main__":
    print(compare())
