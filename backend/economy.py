"""Spend by request time, unit economics by session start. Do not mix the two."""

import time
from collections import defaultdict
from decimal import Decimal


class Totals:
    def __init__(self):
        self.calls = self.input = self.output = self.tokens = self.missing = (
            self.unpriced
        ) = 0
        self.pending = self.unknown = self.held = 0
        self.cost = Decimal(0)

    def add(self, r):
        self.calls += 1
        if r["state"] in ("unknown", "pending"):
            self.held += r["held"]
            self.pending += int(r["state"] == "pending")
            self.unknown += int(r["state"] == "unknown")
        self.input += r["prompt"] or 0
        self.output += r["completion"] or 0
        self.tokens += r["total"] or 0
        if r["total"] is None or r["completion"] is None or r["prompt"] is None:
            self.missing += 1
        if r["cost"] is None:
            self.unpriced += 1
        else:
            self.cost += Decimal(r["cost"])

    def amount(self, n=1):
        return None if self.unpriced or self.missing or not n else float(self.cost / n)

    def public(self):
        return {**vars(self), "known": float(self.cost), "cost": self.amount()}


def compute(ledger, metrics, start, end, ttl):
    period = Totals()
    groups = {
        k: defaultdict(Totals)
        for k in ("model", "kind", "phase", "mode", "dialog_stage")
    }
    hours = defaultdict(Totals)
    blocked, limited = 0, set()
    cohort, direct, after, incomplete, active = (Totals() for _ in range(5))
    with ledger.reader() as db:
        since = db.execute(
            "SELECT changed FROM budget_settings WHERE version=0"
        ).fetchone()[0]
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='dialogs'"
        ).fetchone()
        sessions = {
            r["sid"]: (None, r["ts"])
            for r in db.execute(
                "SELECT sid,ts FROM llm_usage WHERE state='session' AND ts>=? AND ts<?",
                (start, end),
            )
        }
        cohort_counts = dict(started=len(sessions), answered=0, failed_last_turn=0,
                             active_without_map=0, unfinished=0, mapped=0, missing_snapshot=len(sessions))
        if exists:
            for r in db.execute(
                "SELECT anonymous_id,first_map_at,last_active,assistant_messages,status FROM dialogs WHERE started>=? AND started<?",
                (start, end),
            ):
                if r[0] in sessions:
                    sessions[r[0]] = (r[1], r[2])
                    cohort_counts["missing_snapshot"] -= 1
                    cohort_counts["answered"] += int(r[3] > 0)
                    cohort_counts["failed_last_turn"] += int(r[4] in ("timeout", "error", "unavailable", "cancelled"))
                    if r[1] is not None:
                        cohort_counts["mapped"] += 1
                    elif r[2] <= time.time() - ttl:
                        cohort_counts["unfinished"] += 1
                    else:
                        cohort_counts["active_without_map"] += 1
        for r in db.execute(
            """SELECT * FROM llm_usage WHERE state!='session' AND ts>=?
              AND (ts<? OR sid IN (SELECT sid FROM llm_usage WHERE state='session' AND ts>=? AND ts<?))""",
            (start, end, start, end),
        ):
            sid = r["sid"]
            if r["state"] == "blocked":
                if r["ts"] < end:
                    blocked += 1
                    limited.add(sid)
                continue
            if r["ts"] < end:
                period.add(r)
                hours[int(r["ts"] // 3600) * 3600].add(r)
                for key, group in groups.items():
                    group[r[key] or "other"].add(r)
            if sid in sessions:
                cohort.add(r)
                first, last = sessions[sid]
                if first is not None:
                    if r["ts"] <= first:
                        direct.add(r)
                    else:
                        after.add(r)
                elif last <= time.time() - ttl:
                    incomplete.add(r)
                else:
                    active.add(r)
    maps = sum(first is not None for first, _ in sessions.values())
    n = len(sessions)
    # Legacy data has no session or model attribution. Display separately.
    historic = defaultdict(lambda: {"input": 0, "output": 0, "tokens": 0})
    with metrics.lock:
        for h, k, v in metrics.db.execute(
            """SELECT h,k,n FROM counts WHERE h>=? AND h<?
                   AND k LIKE 'llm.%.%tokens'""",
            (start // 3600, min(end // 3600, int(since // 3600) + 1)),
        ):
            field = {
                "total_tokens": "tokens",
                "prompt_tokens": "input",
                "completion_tokens": "output",
            }.get(k.split(".")[-1])
            if field:
                historic[h * 3600][field] += v
    for ts, agg in historic.items():
        if ts in hours:
            for k in agg:
                agg[k] = max(0, agg[k] - getattr(hours[ts], k))
    return {
        "period": period.public(),
        "since": int(since),
        "groups": {
            k: {name: t.public() for name, t in g.items()} for k, g in groups.items()
        },
        "hourly": {h: t.public() for h, t in hours.items()},
        "historic": historic,
        "blocked": blocked,
        "limited": len(limited),
        "cohort_counts": cohort_counts,
        "sessions": n,
        "maps": maps,
        "avg_tokens": cohort.tokens / n if n and not cohort.missing else None,
        "avg_session": cohort.amount(n),
        "incomplete": incomplete.amount(),
        "active": active.amount(),
        "direct": direct.amount(maps) if not cohort_counts["missing_snapshot"] else None,
        "after_map": after.amount() if not cohort_counts["missing_snapshot"] else None,
        "full": cohort.amount(maps) if not cohort_counts["missing_snapshot"] else None,
    }
