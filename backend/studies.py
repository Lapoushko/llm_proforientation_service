"""Private field studies. No joins with chat sessions or usage metrics."""
from datetime import date
from typing import Literal
from uuid import uuid4

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=1200, str_strip_whitespace=True)


class Attempt(Form):
    seconds: int | None = Field(default=None, strict=True, ge=0, le=86400)
    started: int | None = Field(default=None, strict=True, ge=1, le=9999999999999)
    checks: tuple[bool, bool, bool] = (False, False, False)
    failure: bool = False


class Participant(Form):
    order: Literal["AB", "BA"]
    A: Attempt
    B: Attempt
    notes: str = ""


class Improvement(Form):
    observation: str = ""
    problem: str = ""
    proposal: str = ""
    verification: str = ""
    status: Literal["draft", "planned", "testing", "confirmed"] = "draft"


class Study(Form):
    id: str = Field(default="", pattern="^([a-f0-9]{32})?$")
    revision: int = Field(default=0, ge=0)
    day: date
    version: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=180)
    url: HttpUrl
    participants: list[Participant] = Field(min_length=2, max_length=3)
    improvements: tuple[Improvement, Improvement, Improvement]

    @model_validator(mode="after")
    def protocol(self):
        if any(a.order == b.order for a, b in zip(self.participants, self.participants[1:])):
            raise ValueError("alternate methods")
        if self.url.username or self.url.password:
            raise ValueError("no credentials")
        for item in self.improvements:
            if item.status == "confirmed" and not (
                any(p.notes for p in self.participants) and item.observation and item.problem
                and item.proposal and item.verification
            ):
                raise ValueError("missing observations")
        return self


def install(app, route, authorized, headers):
    def respond(status):
        return Response(status_code=status, headers=headers)

    @app.get(route, include_in_schema=False)
    def read(request: Request):
        if not authorized(request):
            return respond(401)
        with app.state.ledger.reader() as db:
            items = []
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='ux_studies'").fetchone():
                items = [Study.model_validate_json(row[0]).model_dump(mode="json")
                         for row in db.execute("SELECT payload FROM ux_studies ORDER BY rowid DESC")]
        return JSONResponse(items, headers=headers)

    def save(study):
        with app.state.ledger.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ux_studies(
                id TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL)""")
            if not study.id:
                study.id = uuid4().hex
                study.revision = 1
                db.execute("INSERT INTO ux_studies VALUES(?,?,?)",
                           (study.id, study.revision, study.model_dump_json()))
            else:
                study.revision += 1
                changed = db.execute("""UPDATE ux_studies SET revision=?, payload=?
                    WHERE id=? AND revision=?""", (study.revision, study.model_dump_json(),
                                                  study.id, study.revision - 1))
                if not changed.rowcount:
                    return respond(409)
        return JSONResponse(study.model_dump(mode="json"), headers=headers)

    @app.put(route, include_in_schema=False)
    async def write(request: Request):
        if not await run_in_threadpool(authorized, request):
            return respond(401)
        if (request.headers.get("origin") != str(request.base_url).rstrip("/")
                or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
                or request.headers.get("x-puls-admin") != "study"):
            return respond(403)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return respond(415)
        buf = bytearray()
        async for chunk in request.stream():
            buf.extend(chunk)
            if len(buf) > 131072:
                return respond(413)
        try:
            study = Study.model_validate_json(buf)
        except ValidationError:
            return respond(400)
        return await run_in_threadpool(save, study)
