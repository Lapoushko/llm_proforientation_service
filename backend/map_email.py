"""Send only the current server-side map, never client-supplied mail content."""
import hashlib
import os
import re
import smtplib
import ssl
import time
from collections import deque
from email.message import EmailMessage

from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool


class MailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(min_length=1, max_length=128)
    recipient: str = Field(max_length=254)
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")

    @field_validator("recipient")
    @classmethod
    def validate_address(cls, value):
        local, _, domain = value.partition("@")
        labels = domain.split(".")
        if (not re.fullmatch(r"[a-zA-Z0-9_+.%'-]{1,64}", local)
                or local.startswith(".") or local.endswith(".") or ".." in local
                or len(labels) < 2 or not re.fullmatch("[a-zA-Z]{2,63}", labels[-1])
                or any(not re.fullmatch(r"[a-zA-Z0-9-]{1,63}", part)
                       or part.startswith("-") or part.endswith("-") for part in labels)):
            raise ValueError("Invalid address")
        return value


def letter(roles):
    def title(item):
        return item["title"] + (" — " + item["url"] if item["link_kind"] == "platform" else "")

    sections = []
    for i, role in enumerate(roles, 1):
        lines = [f"{i}. " + title(role["role"]), role["reason"]]
        if role["skill_gaps"]:
            lines.append("Что подтянуть — " + ", ".join(role["skill_gaps"]))
        lines.append("Ближайшие шаги")
        lines.extend("• " + title(s["item"]) + " — " + s["why"] for s in role["steps"])
        sections.append("\r\n".join(lines))
    return "\r\n\r\n".join(sections)


def deliver(sender, key_id, secret, recipient, body):
    msg = EmailMessage()
    msg["From"] = f"Пульс <{sender}>"
    msg["To"] = recipient
    msg["Subject"] = "Пульс — карта развития"
    msg.set_content(body, charset="utf-8", cte="base64")
    with smtplib.SMTP_SSL("postbox.cloud.yandex.net", 465, timeout=8, context=ssl.create_default_context()) as client:
        client.login(key_id, secret)
        client.send_message(msg)


def install(app, get_session, ttl, error):
    attempts = deque()

    @app.post("/api/v1/map/email")
    async def send_map(request: MailRequest):
        try:
            session = await get_session(request.session_id)
        except OverflowError:
            return error(503, "busy", "Сервис занят. Повторите позже.")
        if not session or time.monotonic() - session.updated >= ttl:
            return error(404, "session_not_found", "Сессия истекла. Скопируйте карту.")
        body = letter(session.recommendations.values())
        if not body or hashlib.sha256(body.encode()).hexdigest() != request.digest:
            return error(409, "invalid_request", "Карта изменилась. Откройте актуальную карту.")
        sender = os.getenv("PULS_POSTBOX_FROM")
        key_id = os.getenv("PULS_POSTBOX_KEY_ID")
        secret = os.getenv("PULS_POSTBOX_API_KEY")
        if not sender or not key_id or not secret:
            return error(503, "unavailable", "Отправка почты пока не настроена. Скопируйте карту.")
        # One process on the VM. Reserve before the first SMTP await, including failed attempts.
        now = time.monotonic()
        while attempts and now - attempts[0][0] >= 3600:
            attempts.popleft()
        sid, target = (hashlib.sha256(v.encode()).digest() for v in
                       (request.session_id, request.recipient.lower()))
        if (len(attempts) >= 60 or sum(t == target for _, _, t in attempts) >= 3
                or sum(s == sid for _, s, _ in attempts) >= 3
                or any(now - at < 60 and (s == sid or t == target) for at, s, t in attempts)):
            return error(429, "busy", "Слишком много попыток. Попробуйте позже или скопируйте карту.")
        attempts.append((now, sid, target))
        try:
            await run_in_threadpool(deliver, sender, key_id, secret, request.recipient, body)
        except (OSError, ValueError):
            return error(503, "unavailable", "Почтовый сервер не подтвердил отправку. Проверьте почту.")
        return {"accepted": True}
