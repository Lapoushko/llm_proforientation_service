"""Anonymous support metrics. A request is counted on the day the student opened it."""
import json
import math
import sqlite3
import time
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass, field, replace
from statistics import median
from threading import Lock
from uuid import uuid4

from .metrics import count


@dataclass
class RequestStats:
    key: str = field(default_factory=lambda: uuid4().hex)
    started: float = field(default_factory=time.time)
    accepted: float | None = None
    answered: float | None = None
    ended: float | None = None
    outcome: str = ""
    repeat: bool = False
    claims: int = 0
    student: int = 0
    replies: int = 0
    questions: int = 0
    misses: int = 0
    maps: int = 0
    roles: int = 0
    steps: int = 0
    rating: int | None = None
    pending_since: float | None = None
    reply_seconds: float = 0
    reply_count: int = 0

    def message(self, row):
        now = time.time()
        if row["role"] == "student":
            self.student += 1
            if self.pending_since is None:
                self.pending_since = now
            return
        if self.answered is None:
            self.answered = now
        elif self.pending_since is not None:
            self.reply_seconds += max(0, now - self.pending_since)
            self.reply_count += 1
        self.pending_since = None
        self.replies += 1
        self.questions += row.get("status") == "clarify"
        self.misses += row.get("status") == "insufficient_catalog"
        if row.get("hypotheses"):
            self.maps += 1
            self.roles += len(row["hypotheses"])
            self.steps += sum(len(h["steps"]) for h in row["hypotheses"])


class OperatorStats:
    def __init__(self, path):
        self.path = path
        self.pending = {}
        self.lock = Lock()
        self.boot = uuid4().hex
        self.memory = {}
        self.writer = Lock()

    def record(self, stats):
        with self.lock:
            self.pending[stats.key] = replace(stats)
            if len(self.pending) > 4096:
                self.pending.pop(next(iter(self.pending)))
                count("analytics.dropped")

    def finish(self, ticket, outcome):
        if not ticket.closed:
            ticket.closed = True
            ticket.stats.outcome = outcome
            ticket.stats.ended = time.time()
            self.record(ticket.stats)

    def flush(self):
        # Shutdown may race a background thread that is still committing.
        with self.writer:
            self._flush()

    def _flush(self):
        with self.lock:
            batch = self.pending.copy()
        if not batch:
            return
        if self.path == ":memory:":
            with self.lock:
                self.memory.update(batch)
        else:
            try:
                with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
                    db.execute("""CREATE TABLE IF NOT EXISTS operator_requests (
                        id TEXT PRIMARY KEY, started REAL NOT NULL, boot TEXT NOT NULL, snapshot TEXT NOT NULL)""")
                    db.execute("CREATE INDEX IF NOT EXISTS operator_started ON operator_requests(started)")
                    db.executemany("INSERT OR REPLACE INTO operator_requests VALUES (?,?,?,?)",
                                   [(s.key, s.started, self.boot, json.dumps(asdict(s))) for s in batch.values()])
            except sqlite3.Error:
                count("analytics.write_failure")
                return
        with self.lock:
            for key, row in batch.items():
                if self.pending.get(key) is row:
                    self.pending.pop(key)

    def report(self, start, end, sessions, ttl):
        with self.lock:
            recent = {**self.memory, **self.pending}
        rows = {}
        if self.path != ":memory:":
            with closing(sqlite3.connect(self.path, timeout=1)) as db:
                if db.execute("PRAGMA table_info(operator_requests)").fetchone():
                    for boot, payload in db.execute(
                            "SELECT boot,snapshot FROM operator_requests WHERE started>=? AND started<?",
                            (start, end)):
                        row = RequestStats(**json.loads(payload))
                        if not row.outcome and boot != self.boot:
                            row.outcome = "interrupted"
                        rows[row.key] = row
        rows.update({k: r for k, r in recent.items() if start <= r.started < end})
        live = Counter(waiting=0, active=0, unanswered=0)
        longest = None
        now = time.monotonic()
        for session in list(sessions.values()):
            ticket = session.ticket
            if not ticket or ticket.closed or now - session.updated >= ttl:
                continue
            active = bool(ticket.owner and ticket.lease > now)
            live["active" if active else "waiting"] += 1
            if ticket.stats.answered is None:
                live["unanswered"] += 1
                longest = max(longest or 0, time.time() - ticket.stats.started)
        return summarize(rows.values(), start, end, dict(live, longest=longest))


def summarize(rows, start, end, live):
    totals = Counter()
    outcomes = Counter()
    ratings = Counter()
    waits, answers, durations = [], [], []
    step = 3600 if end - start == 86400 else 86400
    series = [[stamp, 0, 0, 0] for stamp in range(start, end, step)]
    for row in rows:
        bucket = series[int((row.started - start) // step)]
        bucket[1] += 1
        totals["requests"] += 1
        totals["repeated"] += row.repeat
        totals["reassigned"] += row.claims > 1
        if row.accepted is not None:
            waits.append(max(0, row.accepted - row.started))
        if row.answered is not None:
            answers.append(max(0, row.answered - row.started))
            bucket[2] += 1
        if row.outcome:
            outcomes[row.outcome] += 1
            totals["unanswered"] += row.answered is None
            totals["abandoned"] += row.outcome == "student" and row.answered is None
            if row.answered is not None and row.outcome in ("operator", "student"):
                durations.append(max(0, row.ended - row.accepted))
        if row.maps:
            totals["with_map"] += 1
            bucket[3] += 1
        if row.rating:
            ratings[row.rating] += 1
        for key in ("student", "replies", "questions", "misses", "maps", "roles", "steps",
                    "reply_seconds", "reply_count"):
            totals[key] += getattr(row, key)
    answers.sort()
    return dict(live=live, totals=totals, outcomes=outcomes, series=series, step=step,
                accepted=len(waits), answered=len(answers), completed=len(durations),
                wait=median(waits) if waits else None,
                first=median(answers) if answers else None,
                first_mean=sum(answers)/len(answers) if answers else None,
                first_p90=answers[math.ceil(len(answers)*0.9)-1] if answers else None,
                duration=median(durations) if durations else None,
                ratings=[ratings[n] for n in range(1, 6)])
