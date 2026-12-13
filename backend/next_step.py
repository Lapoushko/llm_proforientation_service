"""Build the next action from validated map entries and a dated event feed."""
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .observability import event as log_event
from fastapi import Response
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, model_validator


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,120}$")
    title: str = Field(min_length=1, max_length=300)
    start: AwareDatetime
    end: AwareDatetime
    description: str = Field(default="", max_length=4000)
    location: str = Field(default="", max_length=300)
    url: HttpUrl | None = None

    @model_validator(mode="after")
    def check(self):
        if self.end <= self.start or not self.title.strip():
            raise ValueError("Invalid event")
        if self.url and (self.url.scheme != "https" or self.url.username or self.url.password):
            raise ValueError("Invalid event URL")
        return self


def checklist(hypotheses):
    pairs = [(h["role"]["id"], s) for h in hypotheses for s in h["steps"]][:3]
    rows = [{"role_id": role, "item_id": s["item"]["id"], "title": s["item"]["title"],
             "action": "step"} for role, s in pairs]
    # A validated ready response has at least two roles with one step each.
    if len(rows) == 2:
        role, step = pairs[0]
        rows.append({"role_id": role, "item_id": step["item"]["id"], "action": "practice",
                     "title": f"Применить навык «{step['skill']}» на примере из учёбы"})
    return rows


def upcoming(now, path, demo):
    if path:
        records = TypeAdapter(list[Event]).validate_json(Path(path).read_bytes())
        if len({event.id for event in records}) != len(records):
            raise ValueError("Duplicate event ID")
    elif demo:
        start = now.replace(hour=13, minute=0, second=0, microsecond=0)
        if start <= now:
            start += timedelta(days=1)
        records = [Event(id=f"demo-{start.date()}", title="ДЕМО · Разбор карьерной карты",
                         start=start, end=start + timedelta(minutes=45),
                         description="Учебный пример. Это не реальное мероприятие Сбера.")]
    else:
        records = []
    return sorted((e for e in records if e.start > now), key=lambda e: (e.start, e.id))


def escape(value):
    clean = value.replace("\r\n", "\n").replace("\r", "\n")
    clean = "".join(c for c in clean if c.isprintable() or c == "\n")
    return clean.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def fold(line):
    chunks = [bytearray()]
    for char in line:
        raw = char.encode("utf-8")
        if len(chunks[-1]) + len(raw) > 75:
            chunks.append(bytearray(b" "))
        chunks[-1].extend(raw)
    return b"\r\n".join(chunks)


def calendar(event, now):
    def utc(dt):
        return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    uid = uuid5(NAMESPACE_URL, "puls:calendar:" + event.id)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Puls//Student Careers//RU",
             "CALSCALE:GREGORIAN", "BEGIN:VEVENT", f"UID:{uid}@puls.invalid",
             "DTSTAMP:" + utc(now), "DTSTART:" + utc(event.start), "DTEND:" + utc(event.end),
             "SUMMARY:" + escape(event.title)]
    if event.location:
        lines.append("LOCATION:" + escape(event.location))
    if event.description or event.url:
        lines.append("DESCRIPTION:" + escape("\n".join(filter(None, [event.description, str(event.url or "")]))))
    if event.url:
        lines.append("URL:" + str(event.url))
    lines.extend(["END:VEVENT", "END:VCALENDAR"])
    return b"".join(fold(line) + b"\r\n" for line in lines)


def install(app, demo):
    path = os.getenv("CAREER_EVENTS_FILE")
    headers = {"Cache-Control": "no-store"}

    def load(now):
        try:
            return upcoming(now, path, demo)
        except (ValueError, OSError):
            log_event("calendar.feed_unavailable", logging.WARNING)
            return None

    @app.get("/api/v1/events/next")
    def next_event():
        events = load(datetime.now(timezone.utc))
        if events is None:
            return Response(status_code=503, headers=headers)
        event = events[0].model_dump(mode="json") if events else None
        return JSONResponse({"event": event, "demo": bool(demo and not path)}, headers=headers)

    @app.get("/api/v1/events/{event_id}.ics")
    def download(event_id: str):
        now = datetime.now(timezone.utc)
        events = load(now)
        if events is None:
            return Response(status_code=503, headers=headers)
        event = next((e for e in events if e.id == event_id), None)
        if not event:
            return Response(status_code=404, headers=headers)
        return Response(calendar(event, now), media_type="text/calendar; charset=utf-8",
                        headers={**headers, "Content-Disposition": 'attachment; filename="puls-event.ics"'})
