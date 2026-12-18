"""Local-first read interface. Only explicitly configured public adapters run."""
import ssl
import certifi
import json
import logging
import re
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Protocol
from urllib.request import urlopen

from .skills import TERMS, normalize, skills
from .sources import SOURCES


@dataclass(frozen=True)
class Candidate:
    source: str
    external_id: str
    title: str
    url: str
    kind: str
    paid: bool | None = None

    @property
    def id(self):
        return f"{self.source}:{self.external_id}"


class Adapter(Protocol):
    offline: bool
    key: str
    kind: str

    def search(self, skill_ids: frozenset[str], limit: int) -> list[Candidate]: ...


def public_get(url, timeout=8):
    """Use a dedicated CA bundle; keep chain, date and hostname verification."""
    return urlopen(url, timeout=timeout, context=ssl.create_default_context(cafile=certifi.where()))


class LetiPrograms:
    offline = False
    key = "leti"
    kind = "program"
    endpoint = "https://digital.etu.ru/trajectories/api/integrations/data-access/programs"

    def __init__(self):
        self.lock = Lock()
        self.expires = 0
        self.rows = []

    def fetch(self):
        # Fixed endpoint. No profile, query, session ID or credentials leave the process.
        with public_get(self.endpoint, timeout=5) as response:
            raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("LETI response too large")
        rows = json.loads(raw)
        if not isinstance(rows, list):
            raise ValueError("Unexpected program format")
        return rows

    def search(self, skill_ids, limit):
        with self.lock:
            if monotonic() >= self.expires:
                self.rows = self.fetch()
                self.expires = monotonic() + 900
            rows = self.rows
        results = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            ref, title, profile = (row.get(k) for k in ("id", "specialty", "profile"))
            if not isinstance(ref, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,300}", ref):
                continue
            if not isinstance(title, str) or not title.strip():
                continue
            label = " ".join(title.split())
            if isinstance(profile, str) and profile.strip():
                label += " — " + " ".join(profile.split())
            if len(label) > 600 or not skills(label).intersection(skill_ids):
                continue
            results[ref] = Candidate(self.key, ref, label, self.endpoint, self.kind)
        return list(results.values())[:limit]


@dataclass
class Result:
    cards: list[dict]
    candidates: list[Candidate]
    unavailable: list[str]


class Knowledge:
    def __init__(self, catalog, adapters=()):
        self.catalog = catalog
        self.adapters = tuple(adapters)
        registry = {s.key for s in SOURCES}
        if any(a.key not in registry for a in self.adapters):
            raise ValueError("Unregistered provider")

    def retrieve(self, query, types, limit=5, *, refresh=False):
        cards = self.catalog.search_catalog(query, types, limit)
        result = Result(cards, [], [])
        if limit <= 0:
            return result
        keys = frozenset(skills(query))
        if not keys:
            return result
        seen = {normalize(c["title"]) for c in cards}
        candidates = {}
        for source in self.adapters:
            if len(cards) >= limit and not refresh and getattr(source, "offline", False) is not True:
                continue
            if source.kind not in types:
                continue
            try:
                for item in source.search(keys, limit):
                    title = normalize(item.title)
                    if (item.source != source.key or item.kind != source.kind or not title
                            or not item.url.startswith("https://") or title in seen
                            or item.id in candidates):
                        continue
                    seen.add(title)
                    candidates[item.id] = item
            except Exception:
                logging.getLogger(__name__).warning("Knowledge source unavailable: %s", source.key)
                result.unavailable.append(source.key)
        # Give different formats a place before repeating the same type of resource.
        ranked = []
        counts = {}
        for item in candidates.values():
            overlap = len(skills(item.title).intersection(keys))
            bucket = (overlap, item.kind, item.source)
            rank = counts.get(bucket, 0)
            counts[bucket] = rank + 1
            ranked.append(((-overlap, rank, {"course": 0, "discipline": 1}.get(item.kind, 2)), item))
        result.candidates = [item for _, item in sorted(ranked, key=lambda pair: pair[0])[:limit]]
        return result

    def plan(self, role_id, known=()):
        """Evidence-based suggestions; the caller still validates IDs before generation."""
        role = self.catalog.items[role_id]
        if role.type != "role":
            raise ValueError("Expected role ID")
        graph = self.catalog.graph
        gaps = graph.evidence(role_id, known)
        completed = set().union(*(skills(s) for s in known))
        steps = []
        for key in graph.learning_order(gaps, completed):
            title = TERMS[key][1]
            items = self.retrieve(title, ["article", "course", "test", "other", "program", "discipline"], 3)
            items.cards = [c for c in items.cards if key in graph.edges[c["id"]]]
            steps.append({"skill": key, "evidence": gaps.get(key), "resources": items})
        return steps
