import asyncio
from types import SimpleNamespace

import pytest

from app.providers import keyring
from app.providers.errors import ProviderRequestError


def configure_pool(monkeypatch):
    monkeypatch.setattr(
        keyring,
        "get_settings",
        lambda: SimpleNamespace(
            openai_api_keys="key-one,key-two",
            openai_api_key=None,
        ),
    )
    keyring._counters["openai"] = iter([0])


def test_non_streaming_request_fails_over_after_auth_or_quota_error(monkeypatch):
    configure_pool(monkeypatch)
    attempted = []

    async def operation(api_key):
        attempted.append(api_key)
        if api_key == "key-one":
            raise ProviderRequestError("quota exceeded", 429)
        return {"ok": True}

    result = asyncio.run(keyring.call_with_provider_keys("openai", operation))
    assert result == {"ok": True}
    assert attempted == ["key-one", "key-two"]


def test_non_streaming_request_does_not_fail_over_on_server_error(monkeypatch):
    configure_pool(monkeypatch)
    attempted = []

    async def operation(api_key):
        attempted.append(api_key)
        raise ProviderRequestError("upstream unavailable", 503)

    with pytest.raises(ProviderRequestError):
        asyncio.run(keyring.call_with_provider_keys("openai", operation))
    assert attempted == ["key-one"]


def test_stream_fails_over_only_before_first_event(monkeypatch):
    configure_pool(monkeypatch)
    attempted = []

    async def operation(api_key):
        attempted.append(api_key)
        if api_key == "key-one":
            raise ProviderRequestError("invalid key", 401)
        yield {"type": "text", "text": "ok"}

    async def collect():
        return [event async for event in keyring.stream_with_provider_keys("openai", operation)]

    assert asyncio.run(collect()) == [{"type": "text", "text": "ok"}]
    assert attempted == ["key-one", "key-two"]


def test_stream_never_restarts_after_partial_output(monkeypatch):
    configure_pool(monkeypatch)
    attempted = []

    async def operation(api_key):
        attempted.append(api_key)
        yield {"type": "text", "text": "partial"}
        raise ProviderRequestError("connection failed", 429)

    async def collect():
        return [event async for event in keyring.stream_with_provider_keys("openai", operation)]

    with pytest.raises(ProviderRequestError):
        asyncio.run(collect())
    assert attempted == ["key-one"]
