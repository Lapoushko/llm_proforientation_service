"""Bounded LRU. Only catalog cards and opaque digests live in the shared cache."""
import hashlib
import json
import logging
import os
import time
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
from threading import Lock
from unicodedata import normalize

from .metrics import count

log = logging.getLogger("uvicorn.error")


def normalized(text):
    return " ".join(normalize("NFKC", text).casefold().split())


@dataclass
class Searches:
    hits: int = 0
    misses: int = 0


class SearchCache:
    def __init__(self):
        try:
            self.ttl = float(os.getenv("CAREER_CACHE_TTL", "300"))
            self.size = int(os.getenv("CAREER_CACHE_SIZE", "512"))
        except ValueError:
            self.ttl = self.size = 0
            log.warning("invalid cache settings, using direct search")
        self.entries = OrderedDict()
        self.lock = Lock()
        # Equal requests share a lock, unrelated searches can run in parallel.
        self.stripes = [Lock() for _ in range(64)]

    def _read(self, key):
        with self.lock:
            entry = self.entries.get(key)
            if entry and entry[0] > time.monotonic():
                self.entries.move_to_end(key)
                return deepcopy(entry[1])
            self.entries.pop(key, None)

    def _write(self, key, rows):
        with self.lock:
            self.entries[key] = time.monotonic() + self.ttl, deepcopy(rows)
            while len(self.entries) > self.size:
                self.entries.popitem(last=False)

    def search(self, catalog, query, types, limit, scope, stats, filters=None):
        def fetch():
            stats.misses += 1
            count("rag.cache_miss")
            return catalog.search_catalog(query, types, limit, **(filters or {}))

        if self.ttl <= 0 or self.size <= 0:
            return fetch()
        try:
            version = getattr(catalog, "catalog_version", None)
            version = version() if callable(version) else version
            raw = json.dumps([scope, version, normalized(query), sorted(set(types)), limit,
                              filters or {}], sort_keys=True)
            key = hashlib.sha256(raw.encode()).digest()
        except Exception:
            log.warning("rag cache key unavailable")
            return fetch()

        with self.stripes[key[0] % len(self.stripes)]:
            try:
                rows = self._read(key)
            except Exception:
                log.warning("rag cache read failed")
                return fetch()
            if rows is not None:
                stats.hits += 1
                count("rag.cache_hit")
                return rows
            rows = fetch()
            try:
                self._write(key, rows)
            except Exception:
                log.warning("rag cache write failed")
            return rows
