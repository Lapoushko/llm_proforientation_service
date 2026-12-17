"""Bridge the optional skill graph and the chat's validated catalog contract."""
import re


def merge_materials(routes, steps):
    # Reserve at most half of the eight model slots for graph suggestions.
    pool = {}
    for rows in routes.values():
        if len(pool) == 4:
            break
        for b in rows:
            cards = ([b["course"]] if "course" in b else []) + b["materials"]
            fresh = next((c for c in cards if c["id"] not in pool), None)
            if fresh:
                pool[fresh["id"]] = fresh
                break
    for c in steps:
        pool.setdefault(c["id"], c)
    return list(pool.values())


def attach_learning(hypotheses, routes):
    for h in hypotheses:
        rows = routes.get(h["role"]["id"])
        if rows is None:
            continue
        h["learning"] = []
        for b in rows:
            row = dict(skill=b["skill"], key=b["key"], resources=[])
            if "discipline" in b:
                row["discipline"] = b["discipline"]
            for card in ([b["course"]] if "course" in b else []) + b["materials"]:
                row["resources"].append({k: card[k] for k in ("id", "title", "url", "link_kind", "type")})
            if "course" in b:
                row["terms"] = b["course"]["description"].split(". ", 1)[0]
            h["learning"].append(row)
    return hypotheses


def graph_plan(routes, candidates, query):
    """Local demonstration uses fixed copy and verified materials only."""
    from .dialog import Decision, ProposedRole, ProposedStep
    if not routes or re.search(r"\b(не|без|кроме|исключи)\b", query, re.I):
        return None
    words = set(re.findall(r"[\w+#]{2,}", query.casefold())) - {
        "мне", "для", "как", "на", "по", "или", "из", "это", "что", "работать", "хочу", "умею"}
    choices, used = [], set()
    for ref, branches in routes.items():
        role = candidates.get(ref)
        if not role:
            continue
        evidence = set(re.findall(r"[\w+#]{2,}", (role.title+" "+role.description).casefold()))
        if not any(len(w) >= 4 or w in {"sql", "git", "bi", "c++", "ios", "vba", "ux", "ui"}
                   for w in words & evidence):
            continue
        for b in branches:
            cards = ([b["course"]] if "course" in b else []) + b["materials"]
            item = next((c for c in cards if c["id"] in candidates and c["id"] not in used), None)
            if not item:
                continue
            used.add(item["id"])
            choices.append(ProposedRole(role_id=ref, skill_gaps=[s["skill"] for s in branches[:4]],
                reason=f"В этой роли можно развивать навык «{b['skill']}».",
                steps=[ProposedStep(item_id=item["id"], skill=b["skill"],
                       why="Разберите пример из материала и повторите его на собственной задаче.")]))
            break
        if len(choices) == 3:
            break
    if len(choices) >= 2:
        return Decision(status="ready", hypotheses=choices,
                        message="По вашему запросу нашлись направления в каталоге. Сравните их планы развития.")
    return None
