"""Bridge the optional skill graph and the chat's validated catalog contract."""
import re

from .catalog import STEP_TYPES
from .context import conflicts_with_preferences


def filter_routes(routes, types, excluded, candidates, specialized):
    """Apply the same preferences to the prompt, map and local recommendations."""
    result = {}
    for ref, rows in routes.items():
        result[ref] = []
        role = candidates[ref]
        role_text = role.title + " " + role.description[:340]

        def allowed(card):
            text = card["title"] + " " + card["description"][:160]
            return (card["type"] in types and not conflicts_with_preferences(card["title"], excluded)
                    and all(not pattern.search(text) or pattern.search(role_text) for pattern in specialized))

        for row in rows:
            if conflicts_with_preferences(row["skill"], excluded):
                continue
            branch = dict(row, materials=[c for c in row["materials"] if allowed(c)])
            if "course" in branch and not allowed(branch["course"]):
                del branch["course"]
            if len(types) < len(STEP_TYPES) or conflicts_with_preferences(branch.get("discipline", ""), excluded):
                branch.pop("discipline", None)
            if len(types) == len(STEP_TYPES) or branch["materials"] or "course" in branch:
                result[ref].append(branch)
    return result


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


def graph_plan(routes, candidates, query, role_materials):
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
            item = next((c for c in cards if c["id"] in candidates and c["id"] in role_materials.get(ref, ()) and c["id"] not in used), None)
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
