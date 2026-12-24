import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError

from app.providers import keyring, openai as openai_module
from app.providers.openai import OpenAIProvider
from app.schemas.chat import ChatCompletionRequest


def test_chat_schema_accepts_openai_function_tools():
    request = ChatCompletionRequest(
        model="gpt-5",
        messages=[{"role": "user", "content": "Find the failing test"}],
        tools=[{
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a file from the workspace",
                "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            },
        }],
        tool_choice="auto",
    )
    assert request.tools[0]["function"]["name"] == "read_file"


def test_chat_schema_rejects_tool_choice_without_tools_and_invalid_tool_messages():
    with pytest.raises(ValidationError):
        ChatCompletionRequest(model="gpt-5", messages=[{"role": "user", "content": "hello"}], tool_choice="auto")
    with pytest.raises(ValidationError):
        ChatCompletionRequest(model="gpt-5", messages=[{"role": "tool", "content": "result"}])


def test_openai_stream_normalizes_tool_call_deltas(monkeypatch):
    async def fake_post_sse(*args, **kwargs):
        yield {
            "event": "message",
            "data": json.dumps({
                "id": "chatcmpl-test",
                "choices": [{
                    "delta": {"tool_calls": [{
                        "index": 0,
                        "id": "call_123",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": '{"path":"README.md"}'},
                    }]},
                    "finish_reason": None,
                }],
            }),
        }
        yield {"event": "message", "data": "[DONE]"}

    monkeypatch.setattr(openai_module, "get_settings", lambda: SimpleNamespace(
        openai_api_key=SecretStr("test-key"),
        openai_base_url="https://api.openai.com/v1",
    ))
    monkeypatch.setattr(openai_module, "post_sse", fake_post_sse)
    monkeypatch.setattr(keyring, "get_settings", lambda: SimpleNamespace(
        openai_api_keys="",
        openai_api_key=SecretStr("test-key"),
    ))

    async def run():
        provider = OpenAIProvider()
        return [event async for event in provider.stream_chat("gpt-5", [{"role": "user", "content": "hello"}])]

    events = asyncio.run(run())
    tool_event = next(event for event in events if event["type"] == "tool_call_delta")
    assert tool_event["tool_call"]["id"] == "call_123"
    assert tool_event["tool_call"]["function"]["name"] == "read_file"
