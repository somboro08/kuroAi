import asyncio
import json
from types import SimpleNamespace

from pydantic import SecretStr

from app.providers import anthropic as anthropic_module, keyring
from app.providers.anthropic import AnthropicProvider, _convert_messages


def test_anthropic_converts_openai_tool_messages_and_system_prompt():
    system, messages = _convert_messages([
        {"role": "system", "content": "Be concise"},
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_1",
            "type": "function",
            "function": {"name": "read_file", "arguments": '{"path":"README.md"}'},
        }]},
        {"role": "tool", "tool_call_id": "call_1", "content": "file contents"},
    ])
    assert system == "Be concise"
    assert messages[0]["content"][0]["type"] == "tool_use"
    assert messages[0]["content"][0]["input"] == {"path": "README.md"}
    assert messages[1]["content"][0]["type"] == "tool_result"


def test_anthropic_normalizes_tool_use_response(monkeypatch):
    async def fake_post_json(*args, **kwargs):
        return {
            "id": "msg_123",
            "content": [
                {"type": "text", "text": "Reading the file."},
                {"type": "tool_use", "id": "toolu_123", "name": "read_file", "input": {"path": "README.md"}},
            ],
            "stop_reason": "tool_use",
            "usage": {"input_tokens": 12, "output_tokens": 8},
        }

    monkeypatch.setattr(anthropic_module, "get_settings", lambda: SimpleNamespace(
        anthropic_api_key=SecretStr("test-key"),
        anthropic_base_url="https://api.anthropic.com/v1",
    ))
    monkeypatch.setattr(anthropic_module, "post_json", fake_post_json)
    monkeypatch.setattr(keyring, "get_settings", lambda: SimpleNamespace(
        anthropic_api_keys="",
        anthropic_api_key=SecretStr("test-key"),
    ))

    async def run():
        provider = AnthropicProvider()
        return await provider.chat(
            "claude-sonnet-4",
            [{"role": "user", "content": "Read README.md"}],
            tools=[{"type": "function", "function": {"name": "read_file", "parameters": {"type": "object"}}}],
            tool_choice="auto",
        )

    result = asyncio.run(run())
    message = result["choices"][0]["message"]
    assert message["tool_calls"][0]["id"] == "toolu_123"
    assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == {"path": "README.md"}
    assert result["choices"][0]["finish_reason"] == "tool_calls"
    assert result["usage"]["total_tokens"] == 20
