"""One anonymous snapshot per conversation. No message, profile or API session ID."""
import logging
import os
import sqlite3
import time
from contextlib import closing
from dataclasses import astuple, dataclass, field
from typing import Protocol
from uuid import uuid4

log = logging.getLogger("uvicorn.error")


@dataclass
class Snapshot:
    anonymous_id: str = field(default_factory=lambda: uuid4().hex)
    started: float = field(default_factory=time.time)
    last_active: float = 0
    stage: str = "start"
    user_messages: int = 0
    assistant_messages: int = 0
    profile_filled: bool = False
    interests_selected: bool = False
    first_map_at: float | None = None
    cache_hits: int = 0
    cache_misses: int = 0
    status: str = "active"
    quick_replies: int = 0
    start_source: str | None = None
    start_code: int | None = None

    def record(self, outcome, profile, searches, issued, *, quick=False):
        # Milestones remain true after corrections. The current stage can move back.
        self.last_active = time.time()
        self.user_messages += 1
        self.assistant_messages += int(outcome in ("ready", "clarify", "insufficient_catalog"))
        self.interests_selected |= bool(profile.get("interests"))
        self.profile_filled |= not profile.get("missing_fields", True)
        self.cache_hits += searches.hits
        self.cache_misses += searches.misses
        if quick:
            self.quick_replies += 1
            # A social exchange does not advance or reset the substantive stage.
            if self.user_messages == 1:
                self.status = outcome
            return
        if issued and self.first_map_at is None:
            self.first_map_at = self.last_active
        if issued:
            self.stage = "map"
        elif outcome == "insufficient_catalog":
            self.stage = "refine"
        elif not profile.get("missing_fields", True):
            self.stage = "profile_complete"
        else:
            self.stage = "interests" if profile.get("interests") else "profile"
        self.status = outcome


class Storage(Protocol):
    def save(self, row: Snapshot) -> None: ...


class SQLiteStorage:
    def __init__(self, path=None):
        self.path = path or os.getenv("CAREER_ANALYTICS_DB") or "backend/dialogs.sqlite3"

    def save(self, row):
        with closing(sqlite3.connect(self.path, timeout=0.15)) as db, db:
            # Serialize schema inspection and migration across concurrent first writes.
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS dialogs (
                anonymous_id TEXT PRIMARY KEY, started REAL NOT NULL, last_active REAL NOT NULL,
                stage TEXT NOT NULL, user_messages INTEGER NOT NULL, assistant_messages INTEGER NOT NULL,
                profile_filled INTEGER NOT NULL, interests_selected INTEGER NOT NULL,
                first_map_at REAL, cache_hits INTEGER NOT NULL, cache_misses INTEGER NOT NULL,
                status TEXT NOT NULL, quick_replies INTEGER NOT NULL DEFAULT 0)""")
            if not any(col[1] == "quick_replies" for col in db.execute("PRAGMA table_info(dialogs)")):
                db.execute("ALTER TABLE dialogs ADD COLUMN quick_replies INTEGER NOT NULL DEFAULT 0")
            columns = {c[1] for c in db.execute("PRAGMA table_info(dialogs)")}
            if "start_source" not in columns:
                db.execute("ALTER TABLE dialogs ADD COLUMN start_source TEXT")
            if "start_code" not in columns:
                db.execute("ALTER TABLE dialogs ADD COLUMN start_code INTEGER")
            db.execute("""INSERT INTO dialogs (
                anonymous_id, started, last_active, stage, user_messages, assistant_messages,
                profile_filled, interests_selected, first_map_at, cache_hits, cache_misses, status, quick_replies,
                start_source, start_code)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(anonymous_id) DO UPDATE SET
                last_active=excluded.last_active, stage=excluded.stage,
                user_messages=excluded.user_messages, assistant_messages=excluded.assistant_messages,
                profile_filled=excluded.profile_filled, interests_selected=excluded.interests_selected,
                first_map_at=excluded.first_map_at, cache_hits=excluded.cache_hits,
                cache_misses=excluded.cache_misses, status=excluded.status,
                quick_replies=excluded.quick_replies
                WHERE excluded.user_messages > dialogs.user_messages""", astuple(row))


def persist(store: Storage, row: Snapshot):
    from .metrics import count
    for delay in (0, 0.02, 0.08):
        if delay:
            time.sleep(delay)
        try:
            store.save(row)
            return True
        except Exception:
            count("analytics.write_failure")
    log.warning("dialog analytics unavailable")
    return False
