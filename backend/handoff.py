"""Single-process live support. Transcripts stay out of analytics and model history."""
import hashlib
import re
import time
from dataclasses import dataclass, field
from typing import Literal
from uuid import uuid4

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from .admin import ASSETS, HEADERS, OPERATOR, OPERATOR_COOKIE
from .catalog import CatalogRecord, STEP_TYPES
from .dialog import Decision, ProposedRole, redact, resolve_hypotheses
from .next_step import checklist
from .operator_stats import RequestStats


def requested(message: str) -> bool:
    text = " ".join(re.findall(r"\w+", message.casefold().replace("ё", "е")))
    text = re.sub(r"^(?:(?:привет|здравствуйте|пожалуйста|я|мне|можно|можете|хочу|нужно|прошу) )+", "", text)
    text = re.sub(r" (?:пожалуйста|срочно)$", "", text)
    if text in {"человек", "живой человек"}:
        return False
    return bool(re.fullmatch(
        r"(?:(?:вызвать|вызови(?:те)?|позвать|позови(?:те)?|пригласи(?:те)?|подключи(?:те|ть)?|"
        r"переведи(?:те)?|переключи(?:те|ть)?|соедини(?:те|ть)?|связаться|обратиться|"
        r"написать|поговорить|пообщаться|нужен|дайте|чат|связь|вызов) )?"
        r"(?:меня )?(?:(?:с|к|на) )?(?:жив(?:ой|ого|ым) )?"
        r"(?:оператор(?:а|ом|у)?|человек(?:а|ом|у)?|поддержк(?:а|у|и|ой)|служб(?:а|у|ой) поддержки)", text))


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["start", "poll", "send", "close", "rate"]
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    session_id: str = Field(min_length=1, max_length=128)
    ticket: str = Field(default="", max_length=36)
    message: str = Field(default="", min_length=1, max_length=4000)
    nonce: str = Field(default="", min_length=1, max_length=64)
    offset: int = Field(default=0, ge=0)


class DeskCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["list", "claim", "send", "close", "search", "recommend"]
    status: Literal["message", "clarify", "insufficient_catalog"] = "message"
    query: str = Field(default="", max_length=300)
    kind: str = Field(default="", max_length=20)
    hypotheses: list[ProposedRole] = Field(default_factory=list, max_length=3)
    ticket: str = Field(default="", max_length=36)
    message: str = Field(default="", min_length=1, max_length=4000)
    nonce: str = Field(default="", min_length=1, max_length=64)


def catalog_action(catalog, cmd):
    source = catalog.snapshot() if hasattr(catalog, "snapshot") else catalog
    if cmd.action == "search":
        types = list(STEP_TYPES) if cmd.kind == "material" else [cmd.kind]
        if not cmd.query or not set(types) <= {"role", *STEP_TYPES}:
            raise ValueError
        records = source.search_catalog(redact(cmd.query), types, 20)
        cards = [CatalogRecord.model_validate(record) for record in records]
        return [dict(id=c.id, title=c.title, type=c.type, description=c.description[:300])
                for c in cards if c.type in types]

    if len(cmd.hypotheses) < 2 or not cmd.nonce or not cmd.message:
        raise ValueError
    decision = Decision(status="ready", message=cmd.message, hypotheses=cmd.hypotheses)
    ids = set()
    for role in decision.hypotheses:
        if not role.reason.strip() or len(role.reason) > 1000:
            raise ValueError
        if any(not gap.strip() or len(gap) > 150 for gap in role.skill_gaps):
            raise ValueError
        ids.add(role.role_id)
        for step in role.steps:
            if len(step.skill) > 150 or len(step.why) > 1000:
                raise ValueError
            ids.add(step.item_id)
    candidates = {key: CatalogRecord.model_validate(source.get_catalog_item(key)) for key in ids}
    roles, dropped = resolve_hypotheses(decision, candidates, source)
    if dropped or len(roles) != len(decision.hypotheses):
        raise ValueError
    return roles


@dataclass
class Ticket:
    id: str = field(default_factory=lambda: str(uuid4()))
    request_text: str = ""
    owner: str = ""
    lease: float = 0
    closed: bool = False
    messages: list = field(default_factory=list)
    seen: set = field(default_factory=set)
    stats: RequestStats = field(default_factory=RequestStats)

    def state(self):
        if self.closed:
            return "closed"
        if self.lease <= time.monotonic():
            self.owner = ""
        return "active" if self.owner else "waiting"

    def append(self, role, cmd, metrics, hypotheses=None):
        key = (role, cmd.nonce)
        if key in self.seen:
            return True
        if not cmd.message or not cmd.nonce or len(self.messages) >= 200:
            return False
        row = dict(role=role, text=redact(cmd.message))
        if role == "operator" and cmd.action == "send" and cmd.status != "message":
            row["status"] = cmd.status
        if hypotheses:
            row.update(hypotheses=hypotheses, checklist=checklist(hypotheses))
        self.stats.message(row)
        metrics.record(self.stats)
        self.messages.append(row)
        self.seen.add(key)
        return True


def open_ticket(session, metrics, text=""):
    ticket = Ticket(request_text=text)
    ticket.stats.repeat = session.ticket is not None
    session.ticket = ticket
    session.updated = time.monotonic()
    metrics.record(ticket.stats)
    return ticket


def install(app, sessions, ttl, authorized, error, catalog):
    metrics = app.state.operator_stats

    @app.get(OPERATOR + "/assets/{name}", include_in_schema=False)
    def asset(name: str, request: Request):
        if name == "style.css" or (name == "operator.js" and authorized(request)):
            return FileResponse(ASSETS / name, headers=HEADERS)
        return Response(status_code=404, headers=HEADERS)

    def missing():
        return error(404, "session_not_found", "Беседа завершена. Начните новую.")

    @app.post("/api/v1/operator")
    async def student(cmd: Command):
        session = sessions.get(cmd.session_id)
        if not session or time.monotonic() - session.updated >= ttl:
            return missing()
        if session.lock.locked():
            return error(409, "busy", "Дождитесь ответа и повторите попытку.")
        async with session.lock:
            if sessions.get(cmd.session_id) is not session:
                return missing()
            ticket = session.ticket
            if cmd.action == "start":
                if not app.state.operator_enabled or not app.state.ledger:
                    return error(503, "unavailable", "Оператор сейчас недоступен.")
                if not ticket or ticket.closed:
                    ticket = open_ticket(session, metrics)
            elif not ticket or cmd.ticket != ticket.id:
                return missing()
            if cmd.action == "send":
                if ticket.closed:
                    return error(409, "closed", "Оператор завершил диалог. Текст сохранён.")
                if not ticket.append("student", cmd, metrics):
                    return error(400, "invalid_request", "Проверьте текст или завершите длинный диалог.")
                session.updated = time.monotonic()
            if cmd.action == "close":
                metrics.finish(ticket, "student")
            if cmd.action == "rate":
                if not ticket.closed or not ticket.stats.replies or not cmd.rating:
                    return error(400, "invalid_request", "Оценка доступна после ответа и завершения чата.")
                ticket.stats.rating = cmd.rating
                metrics.record(ticket.stats)
            return JSONResponse(dict(ticket=ticket.id, state=ticket.state(),
                                     messages=ticket.messages[cmd.offset:]), headers=HEADERS)

    @app.get(OPERATOR, include_in_schema=False)
    async def page(request: Request):
        if not app.state.operator_enabled:
            return Response(status_code=404, headers=HEADERS)
        if not await run_in_threadpool(authorized, request):
            return FileResponse(ASSETS / "operator-login.html", headers=HEADERS)
        return FileResponse(ASSETS / "operator.html", headers=HEADERS)

    @app.post(OPERATOR, include_in_schema=False)
    async def operator(request: Request, cmd: DeskCommand):
        if not await run_in_threadpool(authorized, request):
            return Response(status_code=401, headers=HEADERS)
        if request.headers.get("x-puls-admin") != "operator" or request.headers.get(
                "sec-fetch-site", "same-origin") != "same-origin":
            return Response(status_code=403, headers=HEADERS)
        owner = hashlib.sha256(request.cookies[OPERATOR_COOKIE].encode()).hexdigest()
        now = time.monotonic()
        queue = {s.ticket.id: s for s in sessions.values()
                 if s.ticket and not s.ticket.closed and now - s.updated < ttl}
        for entry in queue.values():
            entry.ticket.state()
            if entry.ticket.owner == owner:
                entry.ticket.lease = now + 60

        def rows():
            return [dict(ticket=key, state=s.ticket.state(), mine=s.ticket.owner == owner,
                         count=len(s.ticket.messages)) for key, s in queue.items() if not s.ticket.closed]

        session = queue.get(cmd.ticket)
        if cmd.action == "list" and not session:
            return JSONResponse(dict(queue=rows()), headers=HEADERS)
        if not session:
            return Response(status_code=409, headers=HEADERS)
        ticket = session.ticket
        if cmd.action == "claim" and not ticket.owner:
            ticket.owner = owner
            ticket.lease = now + 60
            if ticket.stats.accepted is None:
                ticket.stats.accepted = time.time()
            ticket.stats.claims += 1
            metrics.record(ticket.stats)
        if ticket.owner != owner:
            return Response(status_code=409, headers=HEADERS)
        new_map = cmd.action == "recommend" and ("operator", cmd.nonce) not in ticket.seen
        if cmd.action == "search" or new_map:
            try:
                result = await run_in_threadpool(catalog_action, catalog, cmd)
            except ValueError:
                return Response(status_code=400, headers=HEADERS)
            except Exception:
                return Response(status_code=503, headers=HEADERS)
            if (session.ticket is not ticket or ticket.closed or ticket.owner != owner
                    or time.monotonic() - session.updated >= ttl):
                return Response(status_code=409, headers=HEADERS)
            if cmd.action == "search":
                return JSONResponse(dict(items=result), headers=HEADERS)
            async with session.lock:
                if session.ticket is not ticket or ticket.closed or ticket.owner != owner:
                    return Response(status_code=409, headers=HEADERS)
                if ("operator", cmd.nonce) not in ticket.seen:
                    if not ticket.append("operator", cmd, metrics, result):
                        return Response(status_code=400, headers=HEADERS)
                    session.set_map(result)
                    session.updated = time.monotonic()
        if cmd.action == "send":
            if not ticket.append("operator", cmd, metrics):
                return Response(status_code=400, headers=HEADERS)
            session.updated = now
        if cmd.action == "close":
            metrics.finish(ticket, "operator")
            return JSONResponse(dict(queue=rows()), headers=HEADERS)
        history = [dict(role=role, text=turn[name]) for turn in session.history
                   for role, name in (("student", "user"), ("bot", "assistant"))]
        if ticket.request_text:
            history.append(dict(role="student", text=ticket.request_text))
        return JSONResponse(dict(queue=rows(), ticket=ticket.id,
                                 recommendations=list(session.recommendations.values()),
                                 messages=history + ticket.messages), headers=HEADERS)
