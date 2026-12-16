"""Anonymous hourly counters. Only server-defined dimensions reach SQLite."""
import hmac
import logging
import os
import sqlite3
import threading
import time
from collections import Counter
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from .observability import event as log_event
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

EVENTS = (
    "visit", "chat_open", "reset", "map_view", "card_open", "platform_click",
    "role_select", "role_unselect", "gift_open", "theme_apply",
    "voice_browser_start", "voice_browser_success", "voice_browser_error",
    "voice_server_start", "voice_server_success", "voice_server_error", "voice_cancel",
    "feedback_up", "feedback_down", "export_error",
    "export_pdf", "export_docx", "export_pptx", "export_csv", "export_xlsx",
)
BUCKETS = (100, 250, 500, 1000, 2000, 5000, 10000, 15000, 25000)
pending = ContextVar("metrics", default=None)


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    events: list[Literal[*EVENTS]] = Field(min_length=1, max_length=20)


class Presence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tab: UUID


def hour():
    return int(time.time() // 3600)


def count(key, value=1, *, at=None):
    counters = pending.get()
    if counters is not None:
        counters[(hour() if at is None else at, key)] += value


def usage(stage, data):
    if not isinstance(data, dict) or type(data.get("total_tokens")) is not int:
        count("llm.usage_missing")
        return
    for name in ("prompt_tokens", "completion_tokens", "total_tokens"):
        number = data.get(name)
        if type(number) is int and 0 <= number < 10**9:
            count(f"llm.{stage}.{name}", number)


def stamp(h):
    return datetime.fromtimestamp(h * 3600, timezone.utc).isoformat()


def ratio(a, b):
    return round(a / b, 4) if b else None


class Store:
    def __init__(self):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(os.getenv("CAREER_METRICS_DB") or ":memory:",
                                  check_same_thread=False, timeout=1)
        self.db.execute("CREATE TABLE IF NOT EXISTS counts (h INTEGER, k TEXT, n INTEGER, PRIMARY KEY(h,k))")

        self.db.execute("""CREATE TABLE IF NOT EXISTS daily_counts (
            day INTEGER, k TEXT, n INTEGER, PRIMARY KEY(day,k))""")
        self.db.execute("CREATE TABLE IF NOT EXISTS online_peaks (h INTEGER PRIMARY KEY, n INTEGER)")
        self.tabs = {}

    def heartbeat(self, tab):
        with self.lock, self.db:
            now = time.monotonic()
            self.tabs = {key: seen for key, seen in self.tabs.items() if now - seen < 75}
            self.tabs[tab] = now
            current = hour()
            self.db.execute("DELETE FROM online_peaks WHERE h < ?", (current - 367 * 24,))
            self.db.execute("""INSERT INTO online_peaks VALUES (?,?)
                ON CONFLICT(h) DO UPDATE SET n=MAX(n,excluded.n)""", (current, len(self.tabs)))

    def dashboard(self, start, end):
        first, last = start // 3600, (end - 1) // 3600
        with self.lock:
            counters = dict(self.db.execute("""SELECT k,SUM(n) FROM (
                SELECT k,n FROM counts WHERE h BETWEEN ? AND ?
                UNION ALL SELECT k,n FROM daily_counts WHERE day BETWEEN ? AND ?
                ) WHERE k LIKE 'ui.%' OR k LIKE 'llm.%' GROUP BY k""", (first, last, first, last)))
            peak = self.db.execute("SELECT MAX(n) FROM online_peaks WHERE h BETWEEN ? AND ?",
                                   (first, last)).fetchone()[0]
        latency = {}
        for stage in ("decision", "review"):
            key = f"llm.{stage}."
            samples = counters.get(key + "responses", 0)
            latency[stage] = {"samples": samples,
                              "avg_ms": ratio(counters.get(key + "response_ms", 0), samples)}
        return {"features": {name: counters.get("ui." + name, 0) for name in EVENTS},
                "latency": latency, "peak_online": peak}

    def add(self, counters):
        with self.lock, self.db:
            cutoff = hour() - 720
            # Keep days aligned with the dashboard (UTC+5). Archive and prune atomically.
            self.db.execute("""INSERT INTO daily_counts(day,k,n)
                SELECT ((h+5)/24)*24-5,k,SUM(n) FROM counts WHERE h<=? GROUP BY 1,2
                ON CONFLICT(day,k) DO UPDATE SET n=n+excluded.n""", (cutoff,))
            self.db.execute("DELETE FROM counts WHERE h<=?", (cutoff,))
            self.db.execute("DELETE FROM daily_counts WHERE day<?", (hour() - 367*24,))
            self.db.executemany(
                "INSERT INTO counts VALUES(?,?,?) ON CONFLICT(h,k) DO UPDATE SET n=n+excluded.n",
                [(h, k, v) for (h, k), v in counters.items()],
            )

    def report(self, hours, private):
        end = hour()
        start = end - hours + 1
        series = {h: {} for h in range(start, end + 1)}
        total = Counter()
        with self.lock:
            for h, k, n in self.db.execute("SELECT h,k,n FROM counts WHERE h BETWEEN ? AND ?", (start, end)):
                series[h][k] = n
                total[k] += n
        result = dict(start=stamp(start), hours=hours, sessions=total["sessions"],
                      messages=total["chat.http.200"], maps=total["chat.ready"],
                      converted=total["first_map"], roles=total["roles"], steps=total["steps"],
                      conversion=ratio(total["first_map"], total["sessions"]))
        if private:
            result.update(
                counters=dict(total),
                hourly=[dict(hour=stamp(h), counters=c) for h, c in series.items()],
                avg_chat_ms=ratio(total["chat.ms"], total["chat.requests"]),
                avg_turns_to_map=ratio(total["turns_to_map"], total["first_map"]),
                avg_seconds_to_map=ratio(total["ms_to_map"], total["first_map"] * 1000),
                error_rate=ratio(total["chat.errors"], total["chat.requests"]),
            )
        return result


def install(app):
    store = app.state.metrics = Store()
    secret = os.getenv("CAREER_METRICS_KEY", "")
    window, batches = 0, 0
    presence_second, presence_batches = 0, 0

    @app.post("/api/v1/metrics/presence")
    async def presence(batch: Presence):
        nonlocal presence_second, presence_batches
        second = int(time.monotonic())
        if second != presence_second:
            presence_second, presence_batches = second, 0
        if presence_batches >= 30:
            return Response(status_code=429)
        presence_batches += 1
        try:
            await run_in_threadpool(store.heartbeat, batch.tab)
        except sqlite3.Error:
            return Response(status_code=503)
        return Response(status_code=204)

    @app.middleware("http")
    async def collect(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/v1/catalog/"):
            kind = "catalog"
        elif path == "/api/v1/chat":
            kind = "chat"
        elif path == "/api/v1/metrics/events":
            kind = "events"
        else:
            return await call_next(request)
        token = pending.set(Counter())
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            if kind != "events":
                elapsed = round((time.perf_counter() - started) * 1000)
                count(kind + ".requests")
                count(f"{kind}.http.{status}")
                count(kind + ".ms", elapsed)
                if status >= 400:
                    count(kind + ".errors")
                bucket = next((b for b in BUCKETS if elapsed <= b), "over")
                count(f"{kind}.latency.{bucket}")
            data = pending.get()
            pending.reset(token)
            if data:
                try:
                    await run_in_threadpool(store.add, data)
                except sqlite3.Error:
                    log_event("metrics.write_failed", logging.WARNING)

    @app.post("/api/v1/metrics/events")
    async def events(batch: Batch):
        nonlocal window, batches
        second = int(time.monotonic())
        if second != window:
            window, batches = second, 0
        if batches >= 30:
            return Response(status_code=429, headers={"Retry-After": "1"})
        batches += 1
        for event in batch.events:
            count("ui." + event)
        return Response(status_code=204)

    @app.get("/api/v1/metrics")
    def metrics(request: Request, hours: int = 24):
        key = request.headers.get("X-Metrics-Key")
        if key is not None and (not secret or not hmac.compare_digest(key.encode(), secret.encode())):
            return Response(status_code=403)
        if hours not in (1, 24, 168, 720):
            return Response(status_code=400)
        return JSONResponse(store.report(hours, key is not None),
                            headers={"Cache-Control": "no-store", "Vary": "X-Metrics-Key"})
