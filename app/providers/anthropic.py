import json
from collections.abc import AsyncIterator
from typing import Any

from app.core.config import get_settings
from app.providers.base import BaseProvider
from app.providers.errors import ProviderRequestError
from app.providers.http import post_json, post_sse
from app.providers.keyring import call_with_provider_keys, stream_with_provider_keys


def _convert_messages(messages: list[dict[str, Any]]) -> tuple[str | None, list[dict[str, Any]]]:
    system_parts: list[str] = []
    converted: list[dict[str, Any]] = []
    for message in messages:
        role = message["role"]
        if role == "system":
            if message.get("content"):
                system_parts.append(message["content"])
            continue
        if role == "tool":
            converted.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": message["tool_call_id"],
                    "content": message.get("content") or "",
                }],
            })
            continue
        if role == "assistant" and message.get("tool_calls"):
            blocks: list[dict[str, Any]] = []
            if message.get("content"):
                blocks.append({"type": "text", "text": message["content"]})
            for tool_call in message["tool_calls"]:
                function = tool_call.get("function") or {}
                try:
                    arguments = json.loads(function.get("arguments") or "{}")
                except ValueError:
                    arguments = {}
                blocks.append({
                    "type": "tool_use",
                    "id": tool_call.get("id"),
                    "name": function.get("name"),
                    "input": arguments,
                })
            converted.append({"role": "assistant", "content": blocks})
            continue
        converted.append({"role": "assistant" if role == "assistant" else "user", "content": message.get("content") or ""})
    return ("\n".join(system_parts) if system_parts else None), converted


def _convert_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [
        {
            "name": tool["function"]["name"],
            "description": tool["function"].get("description", ""),
            "input_schema": tool["function"]["parameters"],
        }
        for tool in (tools or [])
    ]


def _convert_tool_choice(choice: str | dict[str, Any] | None) -> dict[str, Any] | None:
    if choice == "auto":
        return {"type": "auto"}
    if choice == "required":
        return {"type": "any"}
    if isinstance(choice, dict):
        function = choice.get("function") or {}
        if choice.get("type") == "function" and function.get("name"):
            return {"type": "tool", "name": function["name"]}
    return None


class AnthropicProvider(BaseProvider):
    name = "anthropic"
    supports_tool_calling = True

    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.anthropic_base_url.rstrip("/")

    def _payload(self, model: str, messages: list[dict[str, Any]], kwargs: dict[str, Any]) -> dict[str, Any]:
        system, converted = _convert_messages(messages)
        payload: dict[str, Any] = {
            "model": model,
            "messages": converted,
            "max_tokens": kwargs.get("max_tokens") or 4096,
        }
        if system:
            payload["system"] = system
        if kwargs.get("temperature") is not None:
            payload["temperature"] = kwargs["temperature"]
        tools = _convert_tools(kwargs.get("tools"))
        if tools and kwargs.get("tool_choice") != "none":
            payload["tools"] = tools
            tool_choice = _convert_tool_choice(kwargs.get("tool_choice"))
            if tool_choice:
                payload["tool_choice"] = tool_choice
        return payload

    async def chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        payload = self._payload(model, messages, kwargs)
        result = await call_with_provider_keys(
            "anthropic",
            lambda api_key: post_json(
                f"{self.base_url}/messages",
                {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                payload,
            ),
        )
        content = result.get("content", [])
        text = "".join(block.get("text", "") for block in content if block.get("type") == "text")
        tool_calls = []
        for index, block in enumerate(content):
            if block.get("type") == "tool_use":
                tool_calls.append({
                    "index": index,
                    "id": block.get("id"),
                    "type": "function",
                    "function": {
                        "name": block.get("name"),
                        "arguments": json.dumps(block.get("input") or {}, separators=(",", ":")),
                    },
                })
        usage = result.get("usage", {})
        stop_reason = result.get("stop_reason")
        message: dict[str, Any] = {"role": "assistant", "content": text or None}
        if tool_calls:
            message["tool_calls"] = tool_calls
        return {
            "id": result.get("id"),
            "object": "chat.completion",
            "model": model,
            "choices": [{
                "index": 0,
                "message": message,
                "finish_reason": "tool_calls" if stop_reason == "tool_use" else "length" if stop_reason == "max_tokens" else "stop",
            }],
            "usage": {
                "prompt_tokens": usage.get("input_tokens", 0),
                "completion_tokens": usage.get("output_tokens", 0),
                "total_tokens": usage.get("input_tokens", 0) + usage.get("output_tokens", 0),
            },
        }

    async def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        payload = self._payload(model, messages, kwargs)
        payload["stream"] = True
        async for frame in stream_with_provider_keys(
            "anthropic",
            lambda api_key: post_sse(
                f"{self.base_url}/messages",
                {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                payload,
            ),
        ):
            try:
                event = frame["event"]
                data = json.loads(frame["data"])
            except ValueError as exc:
                raise ProviderRequestError("Anthropic returned malformed stream data") from exc
            if event == "error" or event.endswith("_error"):
                raise ProviderRequestError("Anthropic stream failed")
            if event == "message_start":
                message = data.get("message", {})
                yield {"type": "start", "id": message.get("id")}
                usage = message.get("usage", {})
                yield {"type": "usage", "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0)}
            elif event == "content_block_start":
                block = data.get("content_block", {})
                if block.get("type") == "tool_use":
                    yield {
                        "type": "tool_call_delta",
                        "tool_call": {
                            "index": data.get("index", 0),
                            "id": block.get("id"),
                            "type": "function",
                            "function": {"name": block.get("name"), "arguments": ""},
                        },
                    }
            elif event == "content_block_delta":
                delta = data.get("delta", {})
                if delta.get("type") == "text_delta" and delta.get("text"):
                    yield {"type": "text", "text": delta["text"]}
                elif delta.get("type") == "input_json_delta" and delta.get("partial_json"):
                    yield {
                        "type": "tool_call_delta",
                        "tool_call": {
                            "index": data.get("index", 0),
                            "function": {"arguments": delta["partial_json"]},
                        },
                    }
            elif event == "message_delta":
                delta = data.get("delta", {})
                usage = data.get("usage", {})
                if usage:
                    yield {"type": "usage", "output_tokens": usage.get("output_tokens", 0)}
                if delta.get("stop_reason"):
                    reason = delta["stop_reason"]
                    yield {"type": "finish", "reason": "tool_calls" if reason == "tool_use" else "length" if reason == "max_tokens" else "stop"}

    async def embeddings(self, model: str, input: str | list[str]) -> dict[str, Any]:
        raise NotImplementedError("Anthropic does not expose embeddings")

    async def list_models(self) -> list[str]:
        return ["claude-sonnet-4"]

    async def health_check(self) -> bool:
        return True
