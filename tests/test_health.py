"""/api/health reports whether the provider accepts the key, without waiting for it or leaking its error."""

import asyncio
import time
from types import SimpleNamespace

import anthropic
import pytest

import app
import llm

SECRET = "invalid x-api-key sk-ant-secret"


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(app, "_model", {"ok": None, "at": 0.0, "task": None})
    monkeypatch.setattr(llm, "LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")


def provider(monkeypatch, behaviour):
    calls = []

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = SimpleNamespace(list=self._list)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def _list(self, **kwargs):
            calls.append(kwargs)
            return await behaviour()

    monkeypatch.setattr(anthropic, "AsyncAnthropic", FakeClient)
    return calls


async def ok():
    return []


def sdk_error(kind):
    exc = kind.__new__(kind)  # skip the SDK's constructor, which wants a real HTTP response
    Exception.__init__(exc, SECRET)
    return exc


async def rejected():
    raise sdk_error(anthropic.AuthenticationError)


async def timed_out():
    raise sdk_error(anthropic.APITimeoutError)


async def health_twice():
    first = await app.health()
    await app._model["task"]
    return first, await app.health()


@pytest.mark.parametrize("behaviour, expected", [(ok, True), (rejected, False), (timed_out, False)])
def test_model_ok_follows_the_provider(monkeypatch, capsys, behaviour, expected):
    provider(monkeypatch, behaviour)
    first, second = asyncio.run(health_twice())
    assert first["model_ok"] is None and second["model_ok"] is expected
    assert second["status"] == "ok"  # the site itself is fine, so Docker must not restart it
    assert SECRET not in str(second) + capsys.readouterr().out


def test_a_slow_provider_does_not_slow_the_endpoint(monkeypatch):
    async def slow():
        await asyncio.sleep(30)

    provider(monkeypatch, slow)

    async def run():
        started = time.monotonic()
        body = await app.health()
        await asyncio.sleep(0)
        await app.health()
        elapsed = time.monotonic() - started
        app._model["task"].cancel()
        return body, elapsed

    body, elapsed = asyncio.run(run())
    assert elapsed < 0.5 and body["model_ok"] is None


def test_result_is_cached_and_a_failure_is_rechecked_sooner(monkeypatch):
    calls = provider(monkeypatch, ok)

    async def run():
        await health_twice()
        await app.health()
        assert len(calls) == 1  # cached
        app._model["at"] -= app.MODEL_FAILED_SECONDS + 1
        await app.health()
        assert len(calls) == 1  # a success is still fresh after a minute
        app._model["ok"] = False
        await app.health()
        await app._model["task"]
        assert len(calls) == 2 and app._model["ok"] is True  # a failure is not

    asyncio.run(run())


def test_health_over_http_stays_200_when_the_key_is_rejected(monkeypatch):
    from fastapi.testclient import TestClient

    provider(monkeypatch, rejected)
    with TestClient(app.app) as client:
        client.get("/api/health")
        time.sleep(0.05)
        response = client.get("/api/health")
    assert response.status_code == 200 and response.json()["model_ok"] is False
