import asyncio
import base64
import hashlib
from dataclasses import asdict
from cryptography.fernet import Fernet, InvalidToken
import json
import logging
import os
import re
import sqlite3
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from importlib import import_module
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import map_email, role_day, admin, handoff, budget, demo, metrics, next_step, observability
from .operator_stats import OperatorStats
from .observability import event
from .quick_replies import STARTERS, choose
from .guidance import study
from .analytics import SQLiteStorage, Snapshot, persist
from .context import update_profile
from .search_cache import SearchCache, Searches
from .catalog import CatalogRecord
from .dialog import Refinement, answer, is_test_request, redact
from .gigachat import GigaChat, ProviderUnavailable

load_dotenv(Path(__file__).with_name('.env'), interpolate=False, encoding='utf-8-sig')

SESSION_TTL = 3600
SESSION_LIMIT = 1024
TURN_TIMEOUT = 25
MAX_ACTIVE_TURNS = 4
MAX_PENDING_CHAT = 4
CHANGE_TOPIC = re.compile(
    r"\b(?:передумал[аи]?|сменить (?:направление|профессию|сферу)|"
    r"теперь (?:мне интересн\w*|хочу заниматься|интересует)|вместо этого|давай (?:заново|о другом))\b",
    re.I,
)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    session_id: str | None = Field(default=None, min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=4000)
    demo_profile_id: str | None = None
    starter: int | None = Field(default=None, strict=True, ge=1, le=4)


@dataclass
class Session:
    profile: dict
    analytics: Snapshot = field(default_factory=Snapshot)
    scope: str = field(default_factory=lambda: uuid4().hex)
    cohort: int = field(default_factory=lambda: metrics.hour())
    created: float = field(default_factory=time.monotonic)
    turns: int = 0
    mapped: bool = False
    durable: bool = False
    ticket: handoff.Ticket | None = None
    history: list = field(default_factory=list)
    scenes: dict = field(default_factory=dict)
    recommendations: dict = field(default_factory=dict)
    last_map: list = field(default_factory=list)
    refinement: Refinement = field(default_factory=Refinement)
    updated: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def set_map(self, hypotheses):
        current = {h["role"]["id"]: h for h in hypotheses}
        if current != self.recommendations:
            self.scenes.clear()
        self.recommendations = current
        self.last_map = [[h["role"]["id"], *[step["item"]["id"] for step in h["steps"]]]
                         for h in hypotheses]


def checkpoint_key(sid):
    # The random bearer token never enters SQLite. Separate lookup and encryption keys.
    raw = sid.encode()
    return (hashlib.sha256(b"lookup:" + raw).digest(),
            Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"state:" + raw).digest())))


def save_session(ledger, sid, state, revision, saved):
    key, cipher = checkpoint_key(sid)
    payload = cipher.encrypt(json.dumps(state).encode())
    with ledger.transaction() as db:
        db.execute("DELETE FROM checkpoints WHERE saved<=?", (time.time() - SESSION_TTL,))
        db.execute("""INSERT INTO checkpoints VALUES(?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET saved=excluded.saved, revision=excluded.revision,
            payload=excluded.payload WHERE excluded.revision>checkpoints.revision""",
                   (key, saved, revision, payload))


def restore_session(ledger, sid):
    key, cipher = checkpoint_key(sid)
    with ledger.lock:
        row = ledger.db.execute("SELECT saved,payload FROM checkpoints WHERE id=?", (key,)).fetchone()
    if not row or time.time() - row[0] >= SESSION_TTL:
        return None
    try:
        data = json.loads(cipher.decrypt(row[1]))
        data["analytics"] = Snapshot(**data["analytics"])
        ref = data["refinement"]
        data["refinement"] = Refinement(tuple(ref["messages"]), tuple(ref["types"]), ref["reason"])
        offset = time.monotonic() - time.time()
        return Session(**data, created=offset + data["analytics"].started, updated=offset + row[0])
    except (InvalidToken, ValueError, TypeError, KeyError):
        return None


def error(status, code, message):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def unavailable():
    return error(503, "provider_unavailable", "Сервис временно недоступен. Попробуйте ещё раз.")


class ChatAdmission:
    """Bound in-flight chat requests before reading the body or opening a session."""

    def __init__(self, app, capacity):
        self.app = app
        self.capacity = capacity
        self.in_flight = 0

    async def __call__(self, scope, receive, send):
        if (scope["type"] != "http" or scope["method"] != "POST"
                or scope["path"].rstrip("/") != "/api/v1/chat"):
            await self.app(scope, receive, send)
            return
        if self.in_flight >= self.capacity:
            response = error(503, "provider_unavailable", "Сейчас много запросов. Попробуйте чуть позже.")
            response.headers["Retry-After"] = "5"
            await response(scope, receive, send)
            return
        self.in_flight += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self.in_flight -= 1


def create_app(*, model=None, catalog=None, demo_enabled=None, analytics=None):
    if demo_enabled is None:
        demo_enabled = os.getenv("CAREER_DEMO_MODE") == "1"
    if catalog is None:
        catalog_module = os.getenv("CAREER_CATALOG_MODULE")
        if catalog_module:
            catalog = import_module(catalog_module)
        elif demo_enabled:
            catalog = demo

    @asynccontextmanager
    async def lifespan(app):
        app.state.model = model if model is not None else GigaChat()
        try:
            app.state.ledger = budget.Ledger(getattr(store, "path", ":memory:"))
        except (sqlite3.Error, OSError):
            app.state.ledger = None
            event("budget.unavailable", logging.ERROR)
        async def flush():
            for sid, row in list(backlog.items())[:32]:
                if not await run_in_threadpool(persist, store, row):
                    break
                if backlog.get(sid) is row:
                    backlog.pop(sid)

        async def write_support():
            while True:
                await asyncio.sleep(1)
                if app.state.operator_stats.pending:
                    await run_in_threadpool(app.state.operator_stats.flush)

        async def retry():
            while True:
                await asyncio.sleep(10)
                for entry in list(sessions.values()):
                    if entry.ticket and time.monotonic() - entry.updated >= SESSION_TTL:
                        app.state.operator_stats.finish(entry.ticket, "expired")
                        entry.ticket = None
                await flush()

        worker = asyncio.create_task(retry())
        writer = asyncio.create_task(write_support())
        event("service.started")
        try:
            yield
        finally:
            worker.cancel()
            writer.cancel()
            await asyncio.gather(worker, writer, return_exceptions=True)
            await run_in_threadpool(app.state.operator_stats.flush)
            await flush()
            event("service.stopping")
            if app.state.ledger:
                app.state.ledger.db.close()
            app.state.metrics.db.close()
            if model is None:
                await app.state.model.close()

    app = FastAPI(title="Пульс для студентов", lifespan=lifespan)
    observability.configure()
    metrics.install(app)
    next_step.install(app, demo_enabled)
    store = analytics if analytics is not None else SQLiteStorage()
    app.state.operator_stats = OperatorStats(getattr(store, "path", ":memory:"))
    sessions: dict[str, Session] = {}
    operator_authorized = admin.install(app, store, SESSION_TTL, sessions)
    cache = SearchCache()
    contract = Path(__file__).resolve().parents[1] / "API-CONTRACT.json"
    schema = json.loads(contract.read_text(encoding="utf-8"))
    # Swagger requests should follow the host and port serving this instance.
    schema["servers"] = [{"url": "/"}]
    app.openapi = lambda **kwargs: schema
    capacity = max(1, int(os.getenv("CAREER_SESSION_LIMIT", SESSION_LIMIT)))
    backlog: dict[str, Snapshot] = {}
    limit = os.getenv("CAREER_MAX_TURNS")
    active_limit = max(1, int(limit)) if limit else MAX_ACTIVE_TURNS
    active_turns = asyncio.Semaphore(active_limit)
    pending_limit = max(0, int(os.getenv("CAREER_MAX_PENDING_CHAT", MAX_PENDING_CHAT)))
    app.add_middleware(ChatAdmission, capacity=active_limit + pending_limit)
    origins = os.getenv("CAREER_UI_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    app.add_middleware(
        CORSMiddleware, allow_origins=[origin.strip() for origin in origins.split(",") if origin.strip()],
        allow_methods=["POST", "GET"], allow_headers=["Content-Type", "X-Metrics-Key"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(observability.RequestLog)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError):
        return error(400, "invalid_request", "Проверьте поля запроса и длину сообщения.")

    @app.get("/health/live", include_in_schema=False)
    def live():
        return {"alive": True}

    @app.get("/health/ready", include_in_schema=False)
    def readiness():
        if catalog is None:
            return unavailable()
        if app.state.ledger is None:
            return unavailable()
        try:
            with app.state.ledger.transaction() as db:
                db.execute("UPDATE llm_usage SET held=held WHERE 0")
        except sqlite3.Error:
            return unavailable()
        probes = getattr(app.state, "probe_ids", ())
        if catalog is demo:
            probes = ("role-1", "item-1")
        try:
            for key in probes:
                card = CatalogRecord.model_validate(catalog.get_catalog_item(key))
                if card.id != key:
                    return unavailable()
        except Exception:
            return unavailable()
        configured = model is not None or bool((app.state.model.auth_key or "").strip())
        if not configured and os.getenv("CAREER_REQUIRE_CHAT") == "1":
            return unavailable()
        return {"catalog": "verified" if probes else "configured", "chat_configured": configured}

    @app.get("/api/v1/programs/{role_id}")
    def programs(role_id: str, university: str = Query("", max_length=20),
                 q: str = Query("", max_length=100), offset: int = Query(0, ge=0)):
        lookup = getattr(catalog, "public_programs", None)
        if not lookup:
            return unavailable()
        try:
            result = lookup(role_id, university, q, offset)
        except Exception:
            event("programs.unavailable", logging.WARNING)
            return unavailable()
        return result if result is not None else error(404, "catalog_item_not_found", "Нет такой роли.")

    @app.get("/api/v1/directory/{role_id}")
    def directory(role_id: str):
        lookup = getattr(catalog, "public_directory", None)
        if not lookup:
            return unavailable()
        try:
            result = lookup(role_id)
        except Exception:
            event("directory.unavailable", logging.WARNING)
            return unavailable()
        return result if result is not None else error(404, "catalog_item_not_found", "Нет такой роли.")

    @app.get("/api/v1/catalog/{item_id}", response_model=CatalogRecord)
    def catalog_item(item_id: str):
        if catalog is None:
            return unavailable()
        try:
            record = catalog.get_catalog_item(item_id)
            if record is not None:
                card = CatalogRecord.model_validate(record)
                if card.id != item_id:
                    event("catalog.failure", logging.WARNING, failure="id_mismatch")
                    return unavailable()
                metrics.count("catalog.type." + card.type)
                return card
        except Exception:
            event("catalog.failure", logging.WARNING, failure="lookup")
            return unavailable()
        return error(404, "catalog_item_not_found", "Запись каталога не найдена.")

    def make_room():
        if len(sessions) < capacity:
            return True
        idle = [(s.updated, key) for key, s in sessions.items() if s.durable and not s.lock.locked()
                and (not s.ticket or s.ticket.closed)]
        if not idle:
            metrics.count("sessions.at_capacity")
            return False
        del sessions[min(idle)[1]]
        metrics.count("sessions.evicted")
        return True

    async def get_session(session_id):
        session = sessions.get(session_id)
        if session is None and app.state.ledger:
            restored = await run_in_threadpool(restore_session, app.state.ledger, session_id)
            if restored:
                if session_id not in sessions and not make_room():
                    raise OverflowError("session capacity")
                restored.durable = True
                session = sessions.setdefault(session_id, restored)
        return session

    handoff.install(app, sessions, SESSION_TTL, operator_authorized, error, catalog)
    map_email.install(app, get_session, SESSION_TTL, error)
    role_day.install(app, get_session, store, catalog, SESSION_TTL)

    @app.post("/api/v1/chat")
    async def chat(request: ChatRequest):
        if request.demo_profile_id is not None and (
            request.session_id is not None or not demo_enabled or request.demo_profile_id != "partial-data-profile"
        ):
            return error(400, "invalid_request", "Демо-профиль недоступен для этого запроса.")

        now = time.monotonic()
        for session_id, entry in list(sessions.items()):
            if not entry.lock.locked() and now - entry.updated >= SESSION_TTL:
                if entry.ticket:
                    app.state.operator_stats.finish(entry.ticket, "expired")
                del sessions[session_id]

        first_turn = request.session_id is None
        if first_turn:
            if not make_room():
                event("chat.failure", logging.WARNING, failure="session_limit")
                return unavailable()
            session_id = str(uuid4())
            session = Session(profile=demo.PROFILE if request.demo_profile_id else {})
            code = request.starter
            if code and request.message == STARTERS[code - 1]:
                session.analytics.start_source = "suggestion"
                session.analytics.start_code = code
            else:
                session.analytics.start_source = "manual"
            sessions[session_id] = session
        else:
            session_id = request.session_id
            try:
                session = await get_session(session_id)
            except (sqlite3.Error, OverflowError):
                return unavailable()
            if session is None:
                return error(404, "session_not_found", "Начните новую сессию.")

        if handoff.requested(request.message):
            if not app.state.operator_enabled or not app.state.ledger:
                if first_turn:
                    sessions.pop(session_id, None)
                return error(503, "unavailable", "Оператор сейчас недоступен.")
            if session.lock.locked():
                return error(409, "busy", "Дождитесь ответа и повторите попытку.")
            if not session.ticket or session.ticket.closed:
                handoff.open_ticket(session, app.state.operator_stats, redact(request.message))
                session.refinement = Refinement()
            return dict(session_id=session_id, status="clarify", hypotheses=[],
                        operator_ticket=session.ticket.id,
                        message="Чат передан в очередь. Напишите свой вопрос оператору.")
        if session.ticket and not session.ticket.closed:
            return error(409, "operator_active", "Беседа передана оператору.")
        message = redact(request.message)
        searches = Searches()
        budget_token = None
        issued = False
        local = None
        phase = "queue"
        outcome = "cancelled"
        try:
            async with asyncio.timeout(TURN_TIMEOUT), session.lock:
                async with active_turns:
                    phase = "dialog"
                    if app.state.ledger:
                        deadline = now + TURN_TIMEOUT
                        turn = await run_in_threadpool(app.state.ledger.begin, session.analytics)
                        turn.deadline = deadline
                        budget_token = budget.current.set(turn)
                    elif isinstance(app.state.model, GigaChat):
                        return unavailable()
                    local = choose(message, previous=session.history[-1]["assistant"] if session.history else None,
                                   has_map=bool(session.last_map))
                    if not message:
                        local = ("privacy", "Личные сведения не нужны. Какие задачи или предметы вам интересны?")
                    if local:
                        # A fresh ready response would reset the student's checklist.
                        _, reply = local
                        if local[0] == "opening" and session.profile.get("interests"):
                            reply = "Вы уже обозначили интересы. Какие инструменты вы пробовали в учебном проекте?"
                        status, hypotheses = "clarify", []
                        history = session.history
                    else:
                        if catalog is None:
                            raise ProviderUnavailable("Catalog not configured")
                        changing = CHANGE_TOPIC.search(message)
                        profile, revised = update_profile(session.profile, message, bool(changing))
                        history = [] if revised else session.history
                        scope = uuid4().hex if profile != session.profile or revised else session.scope
                        refinement = Refinement() if revised else session.refinement
                        if len(refinement.messages) >= 3 and not refinement.repeated(message):
                            refinement = Refinement()
                        question = study(profile, message)
                        status, reply, hypotheses = ("clarify", question, []) if question else await answer(
                            app.state.model, catalog, history, message, profile,
                            [] if revised else session.last_map,
                            cache=cache, scope=scope, searches=searches, refinement=refinement,
                        )
                        if status == "insufficient_catalog" and not is_test_request(message):
                            session.refinement, status, reply = refinement.ask(message, reply, profile, history)
                        else:
                            session.refinement = Refinement()
                # Count a delivery only after the entire ready payload can be built.
                if status == "ready":
                    checklist = next_step.checklist(hypotheses)
                if re.search(r"\b(?:хочу|покажи|составь|построй|сформируй|создай)\b[^.!?]{0,40}\bкарту\b", message, re.I):
                    metrics.count("chat.map_requested")
                if status != "ready" and re.search(r"\b(?:составлю|построю|сформирую|подготовлю|соберу)\b[^.!?]{0,40}\bкарту\b", reply, re.I):
                    metrics.count("chat.map_promised")
                if not session.turns:
                    metrics.count("sessions", at=session.cohort)
                    if session.profile:
                        metrics.count("demo_sessions", at=session.cohort)
                session.turns += 1
                if local:
                    metrics.count("chat.quick_replies")
                    if status == "clarify":
                        metrics.count("chat.clarify")
                else:
                    metrics.count("chat." + status)
                    if changing:
                        metrics.count("topic_changes")
                    if revised:
                        session.last_map = []
                        session.scenes.clear()
                        session.recommendations.clear()
                    session.profile = profile
                    session.scope = scope
                    issued = status == "ready" and bool(hypotheses)
                if issued:
                    session.set_map(hypotheses)
                    if not session.mapped:
                        session.mapped = True
                        metrics.count("first_map", at=session.cohort)
                        metrics.count("turns_to_map", session.turns, at=session.cohort)
                        metrics.count("ms_to_map", round(1000 * (time.monotonic() - session.created)), at=session.cohort)
                    metrics.count("roles", len(hypotheses))
                    for h in hypotheses:
                        metrics.count("role." + h["role"]["id"])
                        metrics.count("steps", len(h["steps"]))
                        metrics.count("skill_gaps", len(h["skill_gaps"]))
                        for step in h["steps"]:
                            metrics.count("link." + step["item"]["link_kind"])
                session.history = [*history[-11:], {"user": message, "assistant": reply, "status": status}]
                session.updated = time.monotonic()
                outcome = status
        except (TimeoutError, ProviderUnavailable, sqlite3.Error) as exc:
            outcome = "timeout" if isinstance(exc, TimeoutError) else "unavailable"
            metrics.count("chat." + outcome)
            event("chat.failure", logging.WARNING, failure=outcome, stage=phase)
            return unavailable()
        except Exception:
            outcome = "error"
            raise
        finally:
            if budget_token is not None:
                budget.current.reset(budget_token)
            event("chat.turn", outcome=outcome, duration_ms=round(1000 * (time.monotonic() - now)))
            # No await between increment and copy. Late writes cannot roll back counters.
            session.analytics.record(outcome, session.profile, searches, issued,
                                     quick=bool(local) and outcome in ("ready", "clarify"))
            if not local and outcome == "clarify" and session.refinement.messages:
                session.analytics.stage = "refine"
            if first_turn and not session.history:
                sessions.pop(session_id, None)
            snapshot = replace(session.analytics)
            if app.state.ledger and session.history and outcome in ("ready", "clarify", "insufficient_catalog"):
                state = {k: getattr(session, k) for k in
                         ("profile", "scope", "cohort", "turns", "mapped", "history", "last_map", "recommendations")}
                state.update(analytics=asdict(snapshot), refinement=asdict(session.refinement))
                session.durable = False
                try:
                    await run_in_threadpool(save_session, app.state.ledger, session_id, state,
                                            snapshot.user_messages, snapshot.last_active)
                    if session.analytics.user_messages == snapshot.user_messages:
                        session.durable = str(app.state.ledger.path) != ":memory:"
                except sqlite3.Error:
                    event("checkpoint.failed", logging.ERROR)
            if not await run_in_threadpool(persist, store, snapshot):
                key = snapshot.anonymous_id
                if key not in backlog and len(backlog) >= 1024:
                    metrics.count("analytics.dropped")
                    backlog.pop(next(iter(backlog)))
                if key not in backlog or backlog[key].user_messages < snapshot.user_messages:
                    backlog[key] = snapshot
                    metrics.count("analytics.queued")

        result = {"session_id": session_id, "status": status, "message": reply, "hypotheses": hypotheses}
        if status == "ready":
            result["checklist"] = checklist
        return result

    return app


app = create_app()
