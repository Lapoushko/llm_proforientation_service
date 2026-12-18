"""Extract explicit facts locally. Never infer skills from a recommended role."""
import json
import os
import re
from copy import deepcopy

from .search_cache import normalized

FIELDS = ("interests", "skills", "experience", "goal")
MARKER = re.compile(
    r"\b(?:(?P<interests>интересуюсь|интересу(?:ет|ют)|интерес(?:ен|на|ны|но)|нравится|нравятся|люблю|увлекаюсь)"
    r"|(?P<skills>умею|знаю|владею|навыки|пишу на)"
    r"|(?P<experience>участвовал[аи]?|работал[аи]?|делал[аи]?|разрабатывал[аи]?|опыт|писал[аи]?|собирал[аи]?)"
    r"|(?P<goal>моя цель|цель|хочу))\b", re.I)
CORRECTION = re.compile(r"\b(перепутал[а]?|ошибся|ошиблась|исправляю|точнее|вместо)\b", re.I)
EVENT = re.compile(r"\b(олимпиад|конкурс|проект|круж)(?:\w*)\s+(?:был[аи]?\s+)?по\s+([^,;.!?]+)", re.I)


PREFERENCE = re.compile(
    r"\b(?P<negative>не\s+)?(?:люблю|нравится|нравятся|хочу|интересует|интересуют)"
    r"\b|\b(?P<exclude>без|исключи(?:те)?|кроме)\b", re.I)
TECHNOLOGY = re.compile(r"\b(?:sql|python|java|javascript|kotlin|vba|excel|figma|питон|пайтон)\b", re.I)
CODING = re.compile(r"\b(?:программир\w*|программист\w*|писать код|кодить|кода|кодинга)\b", re.I)
DEVELOPER = re.compile(
    r"\b(?:python|java|javascript|kotlin|разработчик\w*|developer|backend|frontend|программист\w*)\b", re.I)


def update_exclusions(previous, message):
    excluded = set(previous)
    for clause in re.split(r"[.!?;\n]|\b(?:но|зато|а)\b", message, flags=re.I):
        markers = list(PREFERENCE.finditer(clause))
        for i, marker in enumerate(markers):
            end = markers[i + 1].start() if i + 1 < len(markers) else len(clause)
            phrase = re.split(r",\s*(?=(?:я |мне |умею|знаю|владею|подбери|предложи))",
                              clause[marker.end():end], flags=re.I)[0]
            if re.match(r"\s*не только\b", phrase, re.I):
                continue
            topics = {word.casefold() for word in TECHNOLOGY.findall(phrase)}
            if topics.intersection({"питон", "пайтон"}):
                topics = (topics - {"питон", "пайтон"}) | {"python"}
            if CODING.search(phrase):
                topics.add("программирование")
            if marker.group("negative") or marker.group("exclude"):
                excluded.update(topics)
            else:
                excluded.difference_update(topics)
    return sorted(excluded)


def conflicts_with_preferences(title, excluded):
    if "программирование" in excluded and (CODING.search(title) or DEVELOPER.search(title)):
        return True
    return any(word.casefold() in excluded for word in TECHNOLOGY.findall(title))


def update_profile(old, message, changing=False):
    p = deepcopy(old)
    for name in FIELDS:
        p.setdefault(name, None if name == "goal" else [])
    if changing:
        p.update(interests=[], goal=None)
    correction = bool(CORRECTION.search(message))
    revised = changing
    previous = old.get("excluded", [])
    excluded = update_exclusions(previous, message)
    if excluded != previous:
        revised = True
        p["excluded"] = excluded
    # An explicit replacement targets the named fact, never an unrelated one.
    swap = re.search(r"\bне ([^,;.!?]+),?\s+а\s+([^,;.!?]+)", message, re.I)
    if swap:
        before, after = swap.groups()
        for field in FIELDS[:-1]:
            for index, stored in enumerate(p[field]):
                if normalized(stored) == normalized(before):
                    p[field][index] = after.strip()[:180]
                    revised = True
    markers = list(MARKER.finditer(message))
    for i, match in enumerate(markers):
        field = match.lastgroup
        end = markers[i + 1].start() if i + 1 < len(markers) else len(message)
        value = re.split(r"[;!?\n]|\.(?:\s|$)", message[match.end():end])[0].strip(" ,:—-")
        value = re.sub(r"\s+(?:и|а|я|мне)$", "", value, flags=re.I)
        value = re.sub(r"^ещ[её] и ", "", value, flags=re.I)
        negative = bool(re.search(r"\bне\s+$", message[:match.start()], re.I))
        if (not value or (negative and field == "goal")
                or (field == "skills" and match.group().lower() == "навыки"
                    and not message[match.end():].lstrip().startswith(":"))
                or (field == "experience" and match.group().lower() == "опыт"
                    and "?" in message)):
            continue
        if field == "goal":
            if not re.match(r"^(?:карту|посмотреть|начать сначала|узнать|увидеть)\b", value, re.I):
                if p[field] and normalized(p[field]) != normalized(value):
                    revised = True
                p[field] = value[:200]
            continue
        facts = p[field]
        pair = re.match(r"не (.+?),?\s+а\s+(.+)", value, re.I)
        if pair:
            before, value = pair.groups()
            facts[:] = [x for x in facts if normalized(x) != normalized(before)]
            revised = True
        elif correction and len(facts) == 1 and not swap:
            facts.pop()
            revised = True
        if field == "experience":
            value = match.group() + " " + value
            if EVENT.search(value):
                continue
        values = [value] if field == "experience" else re.split(r",\s*|\s+и\s+", value)
        for fact in values:
            fact = fact.strip()[:180]
            if not fact:
                continue
            if negative:
                facts[:] = [x for x in facts if normalized(x) != normalized(fact)]
                revised = True
            elif normalized(fact) not in {normalized(x) for x in facts}:
                facts.append(fact)

    for event, detail in EVENT.findall(message):
        facts = p["experience"]
        fact = dict(олимпиад="олимпиада", конкурс="конкурс", проект="проект", круж="кружок")[event.lower()]
        fact += " по " + detail.strip()[:150]
        previous = next((x for x in facts if event.lower() in x.lower()), None)
        if previous and normalized(previous) == normalized(fact):
            continue
        if previous and (" по " not in previous or correction or "всё-таки" in message):
            facts.remove(previous)
            revised = True
        if normalized(fact) not in {normalized(x) for x in facts}:
            facts.append(fact)
    for field in FIELDS[:-1]:
        p[field] = list({normalized(x): x for x in p[field]}.values())[-24:]
    p["missing_fields"] = [name for name in FIELDS if not p[name]]
    return p, revised


def search_text(profile, recent, message):
    parts = [*profile.get("interests", []), *profile.get("skills", []),
             *profile.get("experience", []), profile.get("goal") or "", *recent, message]
    unique = {}
    for text in reversed(parts):
        if text:
            unique.setdefault(normalized(text), text)
    return " ".join(reversed(unique.values()))[-8000:]


def compact(data, candidates, redact, *, role_materials=None, routes=None):
    """Limit serialized decision data. Preserve the current request and valid JSON."""
    cap = max(6000, int(os.getenv("CAREER_CONTEXT_CHARS", "12000")))
    turns = max(2, min(3, int(os.getenv("CAREER_CONTEXT_TURNS", "2"))))
    data["history"] = [{**h, "user": h["user"][:480], "assistant": h["assistant"][:320]}
                       for h in data["history"][-turns:]]
    profile = data["profile"] = deepcopy(data["profile"])
    for name in FIELDS[:-1]:
        if name in profile:
            profile[name] = profile[name][-6:]
    for entry in data["previous_map"]:
        for item in [entry["role"], *entry["steps"]]:
            item["title"] = item["title"][:140]
            item["description"] = item["description"][:100]

    # Keep catalog relevance as primary rank, boost explicit title matches.
    words = set(re.findall(r"[\w+#]+", normalized(data["message"])))
    seen = set()
    for group, limit in (("roles", 4), ("materials", 8)):
        rows = [r for r in candidates.values() if (r.type == "role") == (group == "roles")]

        def rank(pair):
            index, row = pair
            overlap = len(words.intersection(re.findall(r"[\w+#]+", normalized(row.title))))
            return index - min(2, overlap), -overlap

        ranked = sorted(enumerate(rows), key=rank)
        for _, row in ranked:
            fingerprint = row.type, normalized(row.title), normalized(row.description)
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            data[group].append(dict(id=row.id, type=row.type, title=redact(row.title[:160]),
                                    description=redact(row.description[:260])))
            if group == "roles" and routes and routes.get(row.id):
                data[group][-1]["learning"] = [
                    {"skill": b["skill"], "leti": redact(b.get("discipline", "")[:75]),
                     "openedu": next((redact(m["title"][:90]) for m in b["materials"]
                                      if m.get("source") == "OpenEdu"), ""),
                     "stepik": redact(b.get("course", {}).get("title", "")[:75])}
                    for b in routes[row.id][:4]]
            if group == "materials" and role_materials is not None:
                data[group][-1]["role_ids"] = [role["id"] for role in data["roles"]
                                              if row.id in role_materials.get(role["id"], ())]
            if len(data[group]) == limit:
                break

    def fits():
        return len(json.dumps(data, ensure_ascii=False)) <= cap

    if not fits():
        for role in data["roles"]:
            if "learning" in role:
                role["learning"] = [{"skill": b["skill"]} for b in role["learning"][:2]]
    if not fits():
        for item in data["materials"] + data["roles"]:
            item["description"] = item["description"][:80]
        for group in ("materials", "roles", "history", "previous_map"):
            while len(data[group]) > (2 if group in ("materials", "roles") else 0) and not fits():
                data[group].pop(0 if group == "history" else -1)
        for name in FIELDS[:-1]:
            while profile.get(name) and not fits():
                profile[name].pop(0)
        for group in ("materials", "roles"):
            while data[group] and not fits():
                data[group].pop()
    if not fits():
        return None
    if role_materials:
        visible = {r["id"] for r in data["roles"]}
        for material in data["materials"]:
            material["role_ids"] = [r for r in material["role_ids"] if r in visible]
        data["materials"] = [m for m in data["materials"] if m["role_ids"]]
    return [item["id"] for item in data["roles"] + data["materials"]]
