import asyncio
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.providers.errors import ProviderRequestError
from app.providers.registry import provider_registry
from app.schemas.chat import ChatCompletionRequest
from app.services import chat as chat_service


class _FakeProvider:
    name = "openai"

    def __init__(self):
        self.finished = False

    async def stream_chat(self, **kwargs):
        yield {"type": "start", "id": "provider-completion-id"}
        yield {"type": "text", "text": "first token"}
        self.finished = True
        yield {"type": "usage", "input_tokens": 3, "output_tokens": 2}
        yield {"type": "finish", "reason": "stop"}


def test_chat_stream_relays_deltas_before_provider_finishes(monkeypatch):
    provider = _FakeProvider()
    usage_records = []
    monkeypatch.setattr(provider_registry, "get_provider", lambda model: provider)
    monkeypatch.setattr(chat_service, "record_usage", lambda db, **values: usage_records.append(values))
    monkeypatch.setattr(chat_service, "resolve_organization", lambda db, user, project_id: SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(chat_service, "get_or_create_wallet", lambda db, organization_id: SimpleNamespace(balance_fcfa=Decimal("1000")))
    monkeypatch.setattr(chat_service, "estimate_chat_cost", lambda *args: Decimal("1"))
    monkeypatch.setattr(chat_service, "actual_chat_cost", lambda *args: Decimal("1"))
    monkeypatch.setattr(chat_service, "reserve_wallet_funds", lambda *args, **kwargs: None)
    monkeypatch.setattr(chat_service, "settle_wallet_reservation", lambda *args, **kwargs: None)

    async def consume():
        events = await chat_service.stream_chat_completion(
            SimpleNamespace(scalar=lambda query: True, get=lambda model, slug: SimpleNamespace(active=True, supports_chat=True, supports_streaming=True, supports_tools=True)),
            SimpleNamespace(id=uuid4()),
            ChatCompletionRequest(model="gpt-5", messages=[{"role": "user", "content": "hello"}], stream=True),
            authenticated_project_id=uuid4(),
        )
        role_chunk = await anext(events)
        text_chunk = await anext(events)
        assert "provider-completion-id" in role_chunk
        assert "provider-completion-id" in text_chunk
        assert '"content":"first token"' in text_chunk
        assert not provider.finished
        assert usage_records == []
        remaining = [event async for event in events]
        assert remaining[-1] == "data: [DONE]\n\n"

    asyncio.run(consume())
    assert usage_records[0]["status"] == "success"
    assert usage_records[0]["input_tokens"] == 3
    assert usage_records[0]["output_tokens"] == 2


def test_chat_stream_logs_provider_errors_and_terminates(monkeypatch):
    usage_records = []

    class FailingProvider:
        name = "openai"

        async def stream_chat(self, **kwargs):
            raise ProviderRequestError("upstream detail")
            yield  # Make this an async generator.

    monkeypatch.setattr(provider_registry, "get_provider", lambda model: FailingProvider())
    monkeypatch.setattr(chat_service, "record_usage", lambda db, **values: usage_records.append(values))
    monkeypatch.setattr(chat_service, "resolve_organization", lambda db, user, project_id: SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(chat_service, "get_or_create_wallet", lambda db, organization_id: SimpleNamespace(balance_fcfa=Decimal("1000")))
    monkeypatch.setattr(chat_service, "estimate_chat_cost", lambda *args: Decimal("1"))
    monkeypatch.setattr(chat_service, "actual_chat_cost", lambda *args: Decimal("1"))
    monkeypatch.setattr(chat_service, "reserve_wallet_funds", lambda *args, **kwargs: None)
    monkeypatch.setattr(chat_service, "settle_wallet_reservation", lambda *args, **kwargs: None)

    async def consume():
        events = await chat_service.stream_chat_completion(
            SimpleNamespace(scalar=lambda query: True, get=lambda model, slug: SimpleNamespace(active=True, supports_chat=True, supports_streaming=True, supports_tools=True)),
            SimpleNamespace(id=uuid4()),
            ChatCompletionRequest(model="gpt-5", messages=[{"role": "user", "content": "hello"}], stream=True),
            authenticated_project_id=uuid4(),
        )
        frames = [event async for event in events]
        assert any('"type":"provider_error"' in frame for frame in frames)
        assert frames[-1] == "data: [DONE]\n\n"

    asyncio.run(consume())
    assert usage_records[0]["status"] == "error"
