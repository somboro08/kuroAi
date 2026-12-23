import json
from collections.abc import AsyncIterator
from typing import Any
from app.core.config import get_settings
from app.providers.base import BaseProvider
from app.providers.errors import ProviderConfigurationError, ProviderRequestError
from app.providers.http import post_json, post_sse

class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(self) -> None:
        settings = get_settings()
        if settings.anthropic_api_key is None:
            raise ProviderConfigurationError("ANTHROPIC_API_KEY is not configured")
        self.api_key = settings.anthropic_api_key.get_secret_value()
        self.base_url = settings.anthropic_base_url.rstrip("/")

    async def chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        payload = {"model": model, "messages": messages, "max_tokens": kwargs.pop("max_tokens", None) or 4096, **{key: value for key, value in kwargs.items() if value is not None}}
        result = await post_json(f"{self.base_url}/messages", {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}, payload)
        text = "".join(block.get("text", "") for block in result.get("content", []) if block.get("type") == "text")
        usage = result.get("usage", {})
        return {"id": result.get("id"), "object": "chat.completion", "model": model, "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": result.get("stop_reason") or "stop"}], "usage": {"prompt_tokens": usage.get("input_tokens", 0), "completion_tokens": usage.get("output_tokens", 0), "total_tokens": usage.get("input_tokens", 0) + usage.get("output_tokens", 0)}}

    async def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        payload = {"model": model, "messages": messages, "max_tokens": kwargs.pop("max_tokens", None) or 4096, "stream": True, **{key: value for key, value in kwargs.items() if value is not None}}
        async for frame in post_sse(f"{self.base_url}/messages", {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}, payload):
            try:
                event = frame["event"]
                data = json.loads(frame["data"])
            except ValueError as exc:
                raise ProviderRequestError("Anthropic returned malformed stream data") from exc
            if event == "error" or event.endswith("_error"):
                raise ProviderRequestError("Anthropic stream failed")
            if event == "message_start":
                yield {"type": "start", "id": data.get("message", {}).get("id")}
                usage = data.get("message", {}).get("usage", {})
                yield {"type": "usage", "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0)}
            elif event == "content_block_delta" and data.get("delta", {}).get("type") == "text_delta":
                yield {"type": "text", "text": data["delta"].get("text", "")}
            elif event == "message_delta":
                delta = data.get("delta", {})
                usage = data.get("usage", {})
                if usage:
                    yield {"type": "usage", "output_tokens": usage.get("output_tokens", 0)}
                if delta.get("stop_reason"):
                    reason = delta["stop_reason"]
                    yield {"type": "finish", "reason": "length" if reason == "max_tokens" else "tool_calls" if reason == "tool_use" else "stop"}

    async def embeddings(self, model: str, input: str | list[str]) -> dict[str, Any]:
        raise NotImplementedError("Anthropic does not expose embeddings")

    async def list_models(self) -> list[str]:
        return ["claude-sonnet-4"]

    async def health_check(self) -> bool:
        return True
