import asyncio
import json
import os
import ssl
import time
from uuid import uuid4

import httpx


class ProviderUnavailable(Exception):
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
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ]
        try:
            for attempt in range(2):
                token = await self._authorize()
                response = await self.client.post(
                    "https://api.giga.chat/v1/chat/completions",
                    headers={"Authorization": f"Bearer {token}"},
                    json={
                        "model": self.model,
                        "messages": messages,
                        "temperature": 0.1,
                        "max_tokens": 520 if isinstance(data, dict) and "history" in data else 32,
                    },
                )
                if response.status_code == 401 and attempt == 0:
                    async with self.lock:
                        if self.token == token:
                            self.expires = 0
                    continue
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"].strip()
                if content.startswith("```") and content.endswith("```"):
                    content = content.partition("\n")[2][:-3].strip()
                try:
                    return json.loads(content)
                except json.JSONDecodeError:
                    raise InvalidModelOutput("Invalid model JSON") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, AttributeError, TypeError):
            raise ProviderUnavailable("GigaChat request or response failed") from None
