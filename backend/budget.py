"""Session ledger. Reservations are atomic; unknown spend stays held, never billed as usage."""

import json
import math
import sqlite3
import time
from contextlib import contextmanager, asynccontextmanager, closing
from starlette.concurrency import run_in_threadpool
import anyio
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
from threading import RLock
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

current = ContextVar("budget", default=None)


class Blocked(Exception):
    pass


class Conflict(Exception):
    pass


class Rate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    model: str = Field(pattern=r"^[a-zA-Z0-9._:/+-]{1,128}$")
    input: str = Field(pattern=r"^(0|[1-9][0-9]{0,8})(\.[0-9]{1,8})?$")
    output: str = Field(pattern=r"^(0|[1-9][0-9]{0,8})(\.[0-9]{1,8})?$")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(ge=0)
    limit: int | None = Field(ge=0, le=2**53 - 1)
    reserve: int = Field(ge=0, le=2**53 - 1)
    thresholds: list[int] = Field(min_length=3, max_length=3)
    rates: list[Rate] = Field(max_length=100)

    @model_validator(mode="after")
    def valid(self):
        a, b, c = self.thresholds
        if not 0 < a < b < c < 100:
            raise ValueError("thresholds")
        if self.reserve > (self.limit or 0):
            raise ValueError("reserve")
        if len({r.model for r in self.rates}) != len(self.rates):
            raise ValueError("duplicate model")
        return self


@dataclass
class Turn:
    ledger: object
    sid: str
    phase: str
    mode: str
    map_pending: bool = True
    deadline: float | None = None
    can_use_reserve: bool = False


def mode():
    return current.get().mode if current.get() else "standard"


def policy(config, used):
    limit = config["limit"]
    if limit is None:
        return "standard"
    if used >= limit:
        return "local"
    level = sum(used * 100 >= t * limit for t in config["thresholds"])
    return ("standard", "compact", "map", "economy")[level]


class Ledger:
    def __init__(self, path):
        self.lock = RLock()
        self.db = sqlite3.connect(path, timeout=1, check_same_thread=False)
        self.path = path
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS admin_tokens(digest BLOB PRIMARY KEY, expires REAL);
        CREATE TABLE IF NOT EXISTS admin_errors(ts REAL);
        CREATE TABLE IF NOT EXISTS checkpoints(
          id BLOB PRIMARY KEY, saved REAL, revision INTEGER, payload BLOB);
        CREATE INDEX IF NOT EXISTS checkpoint_time ON checkpoints(saved);
        CREATE TABLE IF NOT EXISTS budget_settings(
          version INTEGER PRIMARY KEY, changed REAL NOT NULL, config TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS model_pricing(
          version INTEGER, model TEXT, input TEXT, output TEXT, changed REAL,
          PRIMARY KEY(version,model));
        CREATE TABLE IF NOT EXISTS llm_usage(
          id TEXT PRIMARY KEY, sid TEXT NOT NULL, ts REAL NOT NULL, model TEXT,
          phase TEXT, kind TEXT, mode TEXT, state TEXT, version INTEGER, held INTEGER DEFAULT 0,
          prompt INTEGER, completion INTEGER, total INTEGER, cost TEXT, http INTEGER);
        CREATE INDEX IF NOT EXISTS usage_session ON llm_usage(sid,ts);
        CREATE INDEX IF NOT EXISTS usage_time ON llm_usage(ts);
        """)
        with self.transaction() as db:
            if "dialog_stage" not in {
                r[1] for r in db.execute("PRAGMA table_info(llm_usage)")
            }:
                db.execute("ALTER TABLE llm_usage ADD COLUMN dialog_stage TEXT")
            if "input_bytes" not in {r[1] for r in db.execute("PRAGMA table_info(llm_usage)")}:
                db.execute("ALTER TABLE llm_usage ADD COLUMN input_bytes INTEGER")
            db.execute("CREATE INDEX IF NOT EXISTS samples ON llm_usage(model,phase,kind,ts)")
        defaults = {
            "version": 0,
            "limit": None,
            "reserve": 0,
            "thresholds": [50, 70, 85],
            "rates": [],
        }
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO budget_settings VALUES (0,?,?)",
                (time.time(), json.dumps(defaults)),
            )

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield self.db

    @contextmanager
    def reader(self):
        if str(self.path) == ":memory:":
            with self.lock:
                yield self.db
        else:
            with closing(sqlite3.connect(self.path, timeout=1)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
                yield db

    def config(self):
        with self.lock:
            return json.loads(
                self.db.execute(
                    "SELECT config FROM budget_settings ORDER BY version DESC LIMIT 1"
                ).fetchone()[0]
            )

    def save(self, settings):
        with self.transaction() as db:
            if self.config()["version"] != settings.version:
                raise Conflict
            cfg = settings.model_dump()
            cfg["version"] += 1
            ts = time.time()
            db.execute(
                "INSERT INTO budget_settings VALUES (?,?,?)",
                (cfg["version"], ts, json.dumps(cfg)),
            )
            db.executemany(
                "INSERT INTO model_pricing VALUES(?,?,?,?,?)",
                [
                    (cfg["version"], r.model, r.input, r.output, ts)
                    for r in settings.rates
                ],
            )
            return cfg

    def used(self, sid):
        with self.lock:
            return self.db.execute(
                "SELECT COALESCE(SUM(coalesce(total,held)),0) FROM llm_usage WHERE sid=?",
                (sid,),
            ).fetchone()[0]

    def begin(self, snapshot):
        sid = snapshot.anonymous_id
        with self.transaction() as db:
            cfg = self.config()
            state = policy(cfg, self.used(sid))
            db.execute(
                """INSERT OR IGNORE INTO llm_usage(id,sid,ts,state,mode)
                        VALUES (?,?,?,'session',?)""",
                (sid, sid, snapshot.started, state),
            )
            return Turn(self, sid, snapshot.stage, state, snapshot.first_map_at is None)

    def local_limit(self, sid):
        with self.transaction() as db:
            db.execute(
                "INSERT INTO llm_usage(id,sid,ts,state,mode) VALUES(?,?,?,'blocked','local')",
                (uuid4().hex, sid, time.time()),
            )

    def estimate(self, model, phase, kind, size):
        # Use the upper envelope of comparable confirmed inputs plus headroom.
        samples = self.db.execute("""SELECT 1.0*prompt/input_bytes FROM llm_usage
            WHERE model=? AND phase=? AND kind=? AND state='done' AND http=200
            AND prompt>0 AND input_bytes BETWEEN ? AND ? ORDER BY ts DESC LIMIT 64""",
                                  (model, phase, kind, size * 0.75, size * 1.25)).fetchall()
        if len(samples) < 32 or size < 512:
            return size
        return max(math.ceil(size / 2), math.ceil(size * max(r[0] for r in samples) * 1.25) + 32)

    def reserve(self, turn, model, phase, kind, messages, maximum):
        # Conservative UTF-8 envelope, including serialized role labels and full output allowance.
        size = len(json.dumps(messages, ensure_ascii=False).encode())
        ticket = uuid4().hex
        with self.transaction() as db:
            cfg = self.config()
            raw_size = size
            if cfg["limit"] is not None:
                size = self.estimate(model, phase, kind, size)
            spent = self.used(turn.sid)
            turn.mode = policy(cfg, spent)
            if turn.mode == "economy" and kind == "decision":
                maximum = max(1, maximum * cfg["thresholds"][1] // 100)
            available = cfg["limit"]
            if available is not None:
                available -= spent
                if turn.map_pending:
                    if phase == "map" and kind == "decision":
                        available -= (cfg["reserve"] + 2) // 3
                    elif not (kind == "review" and phase == "guide"):
                        available -= cfg["reserve"]
                maximum = min(maximum, available - size)
            denied = maximum <= 0
            turn.can_use_reserve = bool(denied and cfg["reserve"] and turn.map_pending
                                       and phase == "guide" and kind == "decision")
            db.execute(
                """INSERT INTO llm_usage(id,sid,ts,model,phase,kind,mode,state,version,held,dialog_stage,input_bytes)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    ticket,
                    turn.sid,
                    time.time(),
                    model,
                    phase,
                    kind,
                    turn.mode,
                    "blocked" if denied else "pending",
                    cfg["version"],
                    0 if denied else size + maximum,
                    turn.phase,
                    raw_size,
                ),
            )
        if denied:
            raise Blocked
        return ticket, maximum

    def reconcile(self, ticket, prompt, completion):
        """Operator-only correction from confirmed provider data. No automatic release."""
        if any(type(n) is not int or not 0 <= n < 10**9 for n in (prompt, completion)):
            raise ValueError("invalid usage")
        return self.finish(ticket, {"prompt_tokens": prompt, "completion_tokens": completion},
                           None, reconcile=True)

    def finish(self, ticket, usage, status, *, reconcile=False):
        def read(k):
            n = usage.get(k) if isinstance(usage, dict) else None
            return n if type(n) is int and 0 <= n < 10**9 else None

        a, b, total = map(read, ("prompt_tokens", "completion_tokens", "total_tokens"))
        if a is not None and b is not None:
            total = max(total or 0, a + b)
        if status == 401 and total is None:
            a = b = total = 0
        with self.transaction() as db:
            r = db.execute(
                "SELECT * FROM llm_usage WHERE id=? AND state=?", (ticket, "unknown" if reconcile else "pending")
            ).fetchone()
            if not r:
                return False
            if reconcile:
                db.execute("""CREATE TABLE IF NOT EXISTS adjustments(
                    id TEXT PRIMARY KEY, changed REAL, previous_hold INTEGER)""")
                db.execute("INSERT INTO adjustments VALUES (?,?,?)", (ticket, time.time(), r["held"]))
                status = r["http"]
            price = db.execute(
                "SELECT input,output FROM model_pricing WHERE version=? AND model=?",
                (r["version"], r["model"]),
            ).fetchone()
            cost = "0" if total == 0 else None
            if price and a is not None and b is not None and a + b == total:
                cost = str((Decimal(price[0]) * a + Decimal(price[1]) * b) / 1000)
            db.execute(
                """UPDATE llm_usage SET prompt=?,completion=?,total=?,cost=?,http=?,state=?
                       WHERE id=?""",
                (
                    a,
                    b,
                    total,
                    cost,
                    status,
                    "unknown" if total is None else "done",
                    ticket,
                ),
            )
            return True


@contextmanager
def attempt(model, phase, kind, messages, maximum):
    turn = current.get()
    info = {"max_tokens": maximum, "status": None, "usage": None}
    if not turn:
        yield info
        return
    ticket, info["max_tokens"] = turn.ledger.reserve(
        turn, model, phase, kind, messages, maximum
    )
    try:
        yield info
    finally:
        if info.get("sent"):
            turn.ledger.finish(ticket, info["usage"], info["status"])
        else:
            # OAuth failed before the request left the process.
            with turn.ledger.transaction() as db:
                db.execute(
                    "DELETE FROM llm_usage WHERE id=? AND state='pending'", (ticket,)
                )


@asynccontextmanager
async def async_attempt(*args):
    # Capture the turn explicitly, and always settle even on cancellation.
    manager = attempt(*args)
    with anyio.CancelScope(shield=True):
        info = await run_in_threadpool(manager.__enter__)
    try:
        yield info
    finally:
        with anyio.CancelScope(shield=True):
            await run_in_threadpool(manager.__exit__, None, None, None)
