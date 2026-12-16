import asyncio
import json
import logging
import os
import ssl
import time
from uuid import uuid4

import httpx

from . import budget
from .metrics import count, usage

from .observability import event


class ProviderUnavailable(Exception):
    pass


class ProviderTimeout(ProviderUnavailable):
    pass


class InvalidModelOutput(ProviderUnavailable):
    """The provider responded, but its generated message was not JSON."""


class GigaChat:
    def __init__(self):
        ca_file = os.getenv("GIGACHAT_CA_BUNDLE")
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(25, connect=8),
            verify=ssl.create_default_context(cafile=ca_file) if ca_file else True,
        )
        self.auth_key = os.getenv("GIGACHAT_CREDENTIALS")
        self.scope = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
        self.model = os.getenv("GIGACHAT_MODEL", "GigaChat-3-Lightning")
        self.review_model = os.getenv("GIGACHAT_REVIEW_MODEL") or self.model
        self.token = ""
        self.expires = 0.0
        self.lock = asyncio.Lock()

    async def close(self):
        await self.client.aclose()

    async def _authorize(self):
        async with self.lock:
            if time.time() + 30 < self.expires:
                return self.token
            if not self.auth_key:
                raise ProviderUnavailable("GigaChat credentials missing")
            response = await self.client.post(
                "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
                headers={
                    "Authorization": f"Basic {self.auth_key}",
                    "RqUID": str(uuid4()),
                    "Accept": "application/json",
                },
                data={"scope": self.scope},
            )
            response.raise_for_status()
            payload = response.json()
            self.token = payload["access_token"]
            self.expires = float(payload["expires_at"]) / 1000
            return self.token

    async def complete(self, system, data):
        turn = budget.current.get()
        decision = "history" in data
        margin = 6 if decision else 1
        remaining = turn.deadline - time.monotonic() if turn and turn.deadline else 25
        if remaining <= margin:
            raise ProviderTimeout
        try:
            async with asyncio.timeout(min(18 if decision else 5, remaining - margin)):
                return await self._request(system, data)
        except TimeoutError:
            count("llm.timeout")
            raise ProviderTimeout from None

    async def _request(self, system, data):
        content = json.dumps(data, ensure_ascii=False)
        if isinstance(data, dict) and "history" in data:
            content += (
                '\nОтвет строго в JSON по шаблону из системного сообщения. '
                'Верни объект с полями status, message, hypotheses. Никакого текста вне JSON.'
            )
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ]
        try:
            for attempt in range(2):
                if budget.mode() == "local":
                    raise budget.Blocked
                scene = isinstance(data, dict) and data.get("stage") == "role_day"
                stage = "decision" if scene or isinstance(data, dict) and "history" in data else "review"
                model = self.review_model if stage == "review" else self.model
                phase = (data.get("stage", "guide") if stage == "decision"
                         else "guide" if "plans" in data else "explore")
                maximum = 1600 if scene else 520 if stage == "decision" else 32
                async with budget.async_attempt(model, phase, stage, messages, maximum) as entry:
                    operation = stage
                    stage = "oauth"
                    token = await self._authorize()
                    stage = operation
                    started = time.perf_counter()
                    count("llm." + stage + ".requests")
                    entry["sent"] = True
                    response = await self.client.post(
                        "https://api.giga.chat/v1/chat/completions",
                        headers={"Authorization": f"Bearer {token}"},
                        json={
                            "model": model,
                            "messages": messages,
                            "temperature": 0.1,
                            "max_tokens": entry["max_tokens"],
                        },
                    )
                    entry["status"] = response.status_code
                    if response.is_success:
                        count(f"llm.{stage}.responses")
                        count(f"llm.{stage}.response_ms",
                              round((time.perf_counter() - started) * 1000))
                    try:
                        payload = response.json()
                    except ValueError:
                        payload = None
                    if isinstance(payload, dict):
                        entry["usage"] = payload.get("usage")
                        usage(stage, entry["usage"])
                elapsed = round((time.perf_counter() - started) * 1000)
                count("llm." + stage + ".ms", elapsed)
                event("gigachat.response", stage=stage, attempt=attempt + 1,
                      status=response.status_code, duration_ms=elapsed)
                count(f"llm.{stage}.http.{response.status_code}")
                if response.status_code == 401 and attempt == 0:
                    event("gigachat.retry", logging.WARNING, retry="refresh_token")
                    async with self.lock:
                        if self.token == token:
                            self.expires = 0
                    continue
                response.raise_for_status()
                if not isinstance(payload, dict):
                    raise ValueError("Invalid response")
                content = payload["choices"][0]["message"]["content"].strip()
                if content.startswith("```") and content.endswith("```"):
                    content = content.partition("\n")[2][:-3].strip()
                try:
                    return json.loads(content)
                except json.JSONDecodeError:
                    # Only a short discovery question can proceed to the regular moderation step.
                    if (isinstance(data, dict) and data.get("stage") == "explore"
                            and len(content) <= 400 and content.endswith("?")
                            and content.count("?") == 1 and not content.startswith(("{", "["))):
                        return {"status": "clarify", "message": content, "hypotheses": []}
                    raise InvalidModelOutput("Invalid model JSON") from None
        except httpx.TimeoutException:
            count("llm.timeout")
            raise ProviderTimeout from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, AttributeError, TypeError) as exc:
            code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else 0
            count("llm." + stage + ".errors")
            event("gigachat.failure", logging.WARNING, stage=stage, error_type=type(exc).__name__, status=code)
            raise ProviderUnavailable("GigaChat request or response failed") from None
