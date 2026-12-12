import asyncio
import json

import httpx
import pytest

from backend.gigachat import GigaChat, ProviderUnavailable


def test_dialog_and_review_models(monkeypatch, provider):
    seen = []

    def respond(request):
        if request.url.path.endswith("/oauth"):
            return httpx.Response(200, json={"access_token": "fake", "expires_at": 4102444800000})
        seen.append(json.loads(request.content)["model"])
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    async def run():
        await provider.close()
        monkeypatch.setenv("GIGACHAT_MODEL", "GigaChat-3-Ultra")
        monkeypatch.setenv("GIGACHAT_REVIEW_MODEL", "GigaChat-3-Lightning")
        model = GigaChat()
        await model.close()
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as model.client:
            await model.complete("ask", {"history": []})
            await model.complete("review", {"question": "test"})

    asyncio.run(run())
    assert seen == ["GigaChat-3-Ultra", "GigaChat-3-Lightning"]


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-only")
    monkeypatch.delenv("GIGACHAT_CA_BUNDLE", raising=False)
    return GigaChat()


def test_refresh_on_401_and_reuse_token(provider):
    tokens = []
    calls = []

    def respond(request):
        if request.url.path.endswith("/oauth"):
            assert request.headers["authorization"] == "Basic test-only"
            tokens.append(f"token-{len(tokens)}")
            return httpx.Response(200, json={"access_token": tokens[-1], "expires_at": 4102444800000})
        calls.append(request.headers["authorization"])
        if len(calls) == 1:
            return httpx.Response(401)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"allow": true}'}}]})

    async def run():
        await provider.close()
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as provider.client:
            for _ in range(2):
                assert await provider.complete("review", {}) == {"allow": True}

    asyncio.run(run())
    assert len(tokens) == 2
    assert calls == ["Bearer token-0", "Bearer token-1", "Bearer token-1"]


@pytest.mark.parametrize("status", [200, 401, 429, 503])
def test_provider_failure_has_bounded_retries(provider, status):
    calls = []

    def respond(request):
        if request.url.path.endswith("/oauth"):
            return httpx.Response(200, json={"access_token": "fake", "expires_at": 4102444800000})
        calls.append(request.url.path)
        return httpx.Response(status, json={"choices": [{"message": {"content": "invalid JSON"}}]})

    async def run():
        await provider.close()
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as provider.client:
            with pytest.raises(ProviderUnavailable):
                await provider.complete("review", {})

    asyncio.run(run())
    assert len(calls) == (2 if status == 401 else 1)


def test_plain_question_is_only_accepted_during_exploration(provider):
    def respond(request):
        if request.url.path.endswith("/oauth"):
            return httpx.Response(200, json={"access_token": "fake", "expires_at": 4102444800000})
        return httpx.Response(200, json={"choices": [{"message": {"content": "Что вас увлекло?"}}]})

    async def run():
        await provider.close()
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as provider.client:
            decision = await provider.complete("ask", {"stage": "explore", "history": []})
            assert decision == {"status": "clarify", "message": "Что вас увлекло?", "hypotheses": []}
            with pytest.raises(ProviderUnavailable):
                await provider.complete("plan", {"stage": "guide", "history": []})

    asyncio.run(run())
