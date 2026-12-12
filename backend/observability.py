"""Structured diagnostics for the API. Never serialize requests or exception messages."""
import asyncio
import json
import logging
import os
import sys
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4

from starlette.responses import JSONResponse

request_id = ContextVar("request_id", default=None)
logger = logging.getLogger("puls.api")
logger.propagate = False
if not logger.handlers:
    logger.addHandler(logging.StreamHandler(sys.stdout))

FIELDS = {"method", "route", "status", "duration_ms", "stage", "failure", "retry",
          "error_type", "outcome", "roles", "materials", "attempt", "location"}
METHODS = {"GET", "HEAD", "OPTIONS", "POST", "PUT", "DELETE", "PATCH"}


def configure():
    level = os.getenv("CAREER_LOG_LEVEL", "INFO").upper()
    logger.setLevel(level if level in {"DEBUG", "INFO", "WARNING", "ERROR"} else "INFO")


def event(name, level=logging.INFO, **fields):
    if not logger.isEnabledFor(level):
        return
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "level": logging.getLevelName(level),
        "service": "backend",
        "event": name,
        "request_id": request_id.get(),
    }
    record.update({k: v for k, v in fields.items() if k in FIELDS})
    logger.log(level, json.dumps(record, separators=(",", ":")))


class RequestLog:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        rid = uuid4().hex
        token = request_id.set(rid)
        started = time.perf_counter()
        status = None
        failed = False

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"x-request-id"]
                message = {**message, "headers": [*headers, (b"x-request-id", rid.encode())]}
            await send(message)

        try:
            await self.app(scope, receive, respond)
        except asyncio.CancelledError:
            status = 499
            raise
        except Exception as exc:
            failed = True
            frame = exc.__traceback__
            location = "unknown"
            while frame:
                module = frame.tb_frame.f_globals.get("__name__", "")
                if module.startswith(("backend.", "catalog_rag.")):
                    location = f"{module}:{frame.tb_lineno}"
                frame = frame.tb_next
            event("http.exception", logging.ERROR, error_type=type(exc).__name__, location=location)
            if status is not None:
                raise RuntimeError("Response interrupted") from None
            response = JSONResponse({"error": {"code": "internal_error",
                                               "message": "Внутренняя ошибка сервиса."}}, status_code=500)
            await response(scope, receive, respond)
        finally:
            try:
                status = status or 500
                route = getattr(scope.get("route"), "path", "unmatched")
                method = scope.get("method")
                level = logging.ERROR if failed or status >= 500 else (
                    logging.WARNING if status >= 400 else logging.INFO)
                if route == "/health/ready" and status == 200:
                    level = logging.DEBUG
                event("http.request", level, method=method if method in METHODS else "OTHER",
                      route=route, status=status, duration_ms=round((time.perf_counter() - started) * 1000, 2))
            finally:
                request_id.reset(token)
