import asyncio
from types import SimpleNamespace

import httpx

from app.providers import http as provider_http


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}
        self.text = "upstream error"

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", "https://provider.test")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("failed", request=request, response=response)

    def json(self):
        return self._payload


class FakeClient:
    responses = []
    calls = 0

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, *args, **kwargs):
        type(self).calls += 1
        return type(self).responses.pop(0)


def test_post_json_retries_429_and_honors_retry_after(monkeypatch):
    FakeClient.responses = [
        FakeResponse(429, headers={"Retry-After": "0"}),
        FakeResponse(200, payload={"ok": True}),
    ]
    FakeClient.calls = 0
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(provider_http.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(provider_http.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(provider_http, "get_settings", lambda: SimpleNamespace(
        provider_max_retries=1,
        provider_retry_base_seconds=0.5,
        provider_timeout_seconds=5,
    ))

    result = asyncio.run(provider_http.post_json("https://provider.test", {}, {"prompt": "test"}))
    assert result == {"ok": True}
    assert FakeClient.calls == 2
    assert sleeps == [0.0]
