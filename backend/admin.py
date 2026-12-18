"""Private, same-origin administration. No conversation identifiers leave SQLite."""
import hmac
import os
import secrets
import sqlite3
import time
from collections import Counter
import hashlib
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response

from starlette.concurrency import run_in_threadpool
from . import budget, economy, studies
from .role_day import summary
from .metrics import hour, ratio

BASE = "/admin/analytics"
COOKIE = "puls_admin"
OPERATOR = "/operator"
OPERATOR_COOKIE = "puls_operator"
ASSETS = Path(__file__).resolve().parents[1] / "frontend" / "admin"
ZONE = timezone(timedelta(hours=5))
HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
}


def usage(store, start, end):
    """Request timestamps are independent of the cohort. Never extrapolate missing hours."""
    keys = ("llm.decision.requests", "llm.review.requests")
    with store.lock:
        rows = store.db.execute("""
            SELECT k,SUM(n) FROM (
                SELECT h,k,n FROM counts WHERE h>=? AND h<?
                UNION ALL SELECT day,k,n FROM daily_counts WHERE day>=? AND day<?
            ) WHERE k IN (?,?) GROUP BY k""", (start // 3600, end // 3600,
                                                start // 3600, end // 3600, *keys)).fetchall()
        first = store.db.execute("""SELECT MIN(t) FROM
            (SELECT MIN(h) t FROM counts UNION ALL SELECT MIN(day) FROM daily_counts)""").fetchone()[0]
    if not rows:
        return None
    counts = dict(rows)
    return dict(decisions=counts.get(keys[0], 0), reviews=counts.get(keys[1], 0),
                since=max(start, first * 3600), hourly_since=max(start, (hour() - 719) * 3600))


def report(path, metrics, start_day, end_day, ttl):
    days = (end_day - start_day).days + 1
    if not 1 <= days <= 366 or start_day.year < 1970 or end_day.year > 9998:
        raise ValueError("date range")
    start = int(datetime.combine(start_day, datetime.min.time(), ZONE).timestamp())
    end = start + 86400 * days
    now = time.time()
    grouped, stages, active_stages = {}, Counter(), Counter()
    starts = Counter()
    total = Counter()
    # Only anonymous aggregates. Quick replies were absent from the first schema.
    if path != ":memory:" and Path(path).exists():
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
            db.execute("BEGIN")
            columns = {r[1] for r in db.execute("PRAGMA table_info(dialogs)")}
            if columns:
                if {"start_source", "start_code"} <= columns:
                    for source, code, count in db.execute("""
                        SELECT start_source, start_code, COUNT(*) FROM dialogs
                        WHERE started>=? AND started<? AND assistant_messages>0
                        GROUP BY 1,2""", (start, end)):
                        if source == "manual":
                            starts["manual"] += count
                        elif source == "suggestion" and code in (1, 2, 3, 4):
                            starts[str(code)] += count
                quick = "SUM(quick_replies)" if "quick_replies" in columns else "0"
                bucket = 300 if days == 1 else 86400
                rows = db.execute(f"""
                    SELECT CAST((started-?)/? AS INTEGER), COUNT(*), COUNT(first_map_at),
                           SUM(user_messages+assistant_messages), SUM(assistant_messages),
                           SUM(interests_selected), SUM(profile_filled),
                           SUM(interests_selected AND first_map_at IS NOT NULL),
                           SUM(cache_hits), SUM(cache_misses), {quick}
                    FROM dialogs WHERE started>=? AND started<? AND assistant_messages>0
                    GROUP BY 1 ORDER BY 1""", (start, bucket, start, end))
                for index, n, maps, length, responses, interests, filled, via, hits, misses, local in rows:
                    grouped[index] = (n, maps)
                    total.update(dialogs=n, maps=maps, length=length, responses=responses,
                                 interests=interests, filled=filled, via=via, hits=hits, misses=misses, local=local)
                # A recent conversation is still active, even without a map.
                for active, stage, n in db.execute("""
                    SELECT last_active>?, CASE WHEN stage IN ('start','profile','interests','profile_complete','refine')
                                THEN stage ELSE 'other' END, COUNT(*)
                    FROM dialogs WHERE started>=? AND started<? AND assistant_messages>0
                        AND first_map_at IS NULL GROUP BY 1,2""", (now - ttl, start, end)):
                    if active:
                        active_stages[stage] = n
                        stages["active"] += n
                    else:
                        stages[stage] = n

    # A compact time axis shows the actual active window for a single day.
    first, last, step = 0, days - 1, 86400
    if days == 1:
        lo, hi = (min(grouped), max(grouped)) if grouped else (0, 287)
        width = 1 if hi - lo < 12 else 3 if hi - lo < 48 else 12
        step = width * 300
        first = max(0, lo // width - 1)
        last = min(287 // width, max(first + 5, hi // width + 1))
        first = min(first, last - 5)
        bins = Counter()
        for index, pair in grouped.items():
            for j in range(2):
                bins[index // width, j] += pair[j]
        grouped = {i: (bins[i, 0], bins[i, 1]) for i in range(first, last + 1)}
    series = [[start + i * step, *grouped.get(i, (0, 0))] for i in range(first, last + 1)]
    n, maps = total["dialogs"], total["maps"]
    try:
        giga = usage(metrics, start, end)
    except sqlite3.Error:
        giga = None
    return dict(starts=starts, role_days=summary(path, start, end), dialogs=n, maps=maps, without=n - maps, conversion=ratio(maps, n),
                average=ratio(total["length"], n), replies=total["length"], stages=stages, active_stages=active_stages,
                interests=total["interests"], filled=total["filled"], via=total["via"],
                hits=total["hits"], misses=total["misses"], local=total["local"],
                responses=total["responses"], series=series, step=step, giga=giga, updated=int(now),
                telemetry=metrics.dashboard(start, end))


def install(app, store, ttl, sessions):
    password = os.getenv("CAREER_ADMIN_PASSWORD", "").strip()
    operator_password = os.getenv("CAREER_OPERATOR_PASSWORD", "").strip()
    if operator_password == password:
        operator_password = ""
    app.state.operator_enabled = bool(operator_password)
    credentials = {BASE: (COOKIE, password), OPERATOR: (OPERATOR_COOKIE, operator_password)}

    def digest(token, destination):
        secret = credentials[destination][1]
        return hmac.digest(secret.encode(), (destination + ":" + token).encode(), hashlib.sha256)

    def authorized(request, destination=BASE):
        name, secret = credentials[destination]
        token = request.cookies.get(name)
        ledger = app.state.ledger
        if not secret or not token or not ledger:
            return False
        with ledger.reader() as db:
            return bool(db.execute("SELECT 1 FROM admin_tokens WHERE digest=? AND expires>?",
                                   (digest(token, destination), time.time())).fetchone())

    def operator_authorized(request):
        return authorized(request, OPERATOR)

    def authenticate(old, form, destination):
        name, secret = credentials[destination]
        ledger = app.state.ledger
        if ledger is None:
            return Response(status_code=503, headers=HEADERS)
        now = time.time()
        with ledger.transaction() as db:
            db.execute("DELETE FROM admin_tokens WHERE expires<=?", (now,))
            db.execute("DELETE FROM admin_errors WHERE ts<=?", (now - 60,))
            if "logout" in form:
                db.execute("DELETE FROM admin_tokens WHERE digest=?", (digest(old, destination),))
                response = RedirectResponse(destination, status_code=303, headers=HEADERS)
                response.delete_cookie(name, path=destination)
                return response
            if db.execute("SELECT COUNT(*) FROM admin_errors").fetchone()[0] >= 8:
                return RedirectResponse(destination + "#limit", status_code=303, headers=HEADERS)
            if not hmac.compare_digest(form.get("password", [""])[0].encode(), secret.encode()):
                db.execute("INSERT INTO admin_errors VALUES (?)", (now,))
                return RedirectResponse(destination + "#error", status_code=303, headers=HEADERS)
            db.execute("DELETE FROM admin_tokens WHERE digest=?", (digest(old, destination),))
            token = secrets.token_urlsafe(32)
            db.execute("INSERT INTO admin_tokens VALUES (?,?)", (digest(token, destination), now + 14400))
            return token

    def redirect(suffix=""):
        return RedirectResponse(BASE + suffix, status_code=303, headers=HEADERS)

    @app.get(BASE, include_in_schema=False)
    def page(request: Request):
        if not password:
            return Response(status_code=404, headers=HEADERS)
        return FileResponse(ASSETS / ("index.html" if authorized(request) else "login.html"), headers=HEADERS)

    studies.install(app, BASE + "/studies", authorized, HEADERS)

    @app.get(BASE + "/effectiveness", include_in_schema=False)
    def effectiveness(request: Request):
        if not authorized(request):
            return redirect()
        return FileResponse(ASSETS / "study.html", headers=HEADERS)

    @app.get(BASE + "/assets/{name}", include_in_schema=False)
    def asset(name: str, request: Request):
        if not password or not (name == "style.css" or name in ("dashboard.js", "economy.js", "study.js", "study.css", "student.pdf") and authorized(request)):
            return Response(status_code=404, headers=HEADERS)
        return FileResponse(ASSETS / name, headers=HEADERS)

    @app.post(OPERATOR + "/session", include_in_schema=False)
    @app.post(BASE + "/session", include_in_schema=False)
    async def login(request: Request):
        destination = OPERATOR if request.url.path == OPERATOR + "/session" else BASE
        name, secret = credentials[destination]
        if not secret or request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            return Response(status_code=403, headers=HEADERS)
        if request.headers.get("content-type") != "application/x-www-form-urlencoded":
            return Response(status_code=400, headers=HEADERS)
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > 1024:
                return Response(status_code=413, headers=HEADERS)
            body.extend(part)
        form = parse_qs(body.decode(errors="replace"))
        token = await run_in_threadpool(authenticate, request.cookies.get(name, ""), form, destination)
        if isinstance(token, Response):
            return token
        response = RedirectResponse(destination, status_code=303, headers=HEADERS)
        response.set_cookie(name, token, max_age=14400, path=destination, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https" or os.getenv("CAREER_ADMIN_SECURE") == "1")
        return response

    @app.get(BASE + "/budget", include_in_schema=False)
    def settings(request: Request):
        if not authorized(request):
            return Response(status_code=401, headers=HEADERS)
        ledger = app.state.ledger
        if not ledger:
            return Response(status_code=503, headers=HEADERS)
        model = app.state.model
        names = {getattr(model, k, "") for k in ("model","review_model")}
        with ledger.lock:
            history = [dict(row) for row in ledger.db.execute(
                "SELECT version,changed,model,input,output FROM model_pricing ORDER BY version DESC LIMIT 100")]
            return JSONResponse(dict(config=ledger.config(),history=history,models=sorted(names-{""})),headers=HEADERS)

    @app.put(BASE + "/budget", include_in_schema=False)
    async def change(request: Request):
        if not await run_in_threadpool(authorized, request):
            return Response(status_code=401, headers=HEADERS)
        if (request.headers.get("sec-fetch-site","same-origin") != "same-origin"
                or request.headers.get("origin") != str(request.base_url).rstrip("/")
                or request.headers.get("x-puls-admin") != "budget"):
            return Response(status_code=403, headers=HEADERS)
        if request.headers.get("content-type","").split(";")[0] != "application/json":
            return Response(status_code=415, headers=HEADERS)
        buf = bytearray()
        async for part in request.stream():
            if len(buf)+len(part)>32768:
                return Response(status_code=413,headers=HEADERS)
            buf.extend(part)
        if not app.state.ledger:
            return Response(status_code=503,headers=HEADERS)
        try:
            cfg = budget.Settings.model_validate_json(buf)
            result = await run_in_threadpool(app.state.ledger.save,cfg)
        except ValueError:
            return Response(status_code=400,headers=HEADERS)
        except budget.Conflict:
            return Response(status_code=409,headers=HEADERS)
        except sqlite3.Error:
            return Response(status_code=503,headers=HEADERS)
        return JSONResponse(result,headers=HEADERS)

    @app.get(BASE + "/data", include_in_schema=False)
    def data(request: Request):
        if not authorized(request):
            return Response(status_code=401, headers=HEADERS)
        try:
            start, end = (date.fromisoformat(request.query_params.get(k, "")) for k in ("start", "end"))
            result = report(store.path, app.state.metrics, start, end, ttl)
            begin = int(datetime.combine(start, datetime.min.time(), ZONE).timestamp())
            stop = begin + ((end-start).days+1)*86400
            result["operators"] = app.state.operator_stats.report(begin, stop, sessions, ttl)
            if app.state.ledger:
                result["ai"] = economy.compute(app.state.ledger, app.state.metrics, begin, stop, ttl)
        except (ValueError, OverflowError):
            return Response(status_code=400, headers=HEADERS)
        except (AttributeError, OSError, sqlite3.Error):
            return Response(status_code=503, headers=HEADERS)
        return JSONResponse(result, headers=HEADERS)

    return operator_authorized
