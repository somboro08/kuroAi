import json
from collections.abc import AsyncIterator
from typing import Any
from app.core.config import get_settings
from app.providers.keyring import call_with_provider_keys, stream_with_provider_keys
from app.providers.base import BaseProvider
from app.providers.errors import ProviderRequestError
from app.providers.http import post_json, post_sse

class OpenAIProvider(BaseProvider):
    name = "openai"
    supports_tool_calling = True

    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.openai_base_url.rstrip("/")

    async def chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        payload = {"model": model, "messages": messages, **{key: value for key, value in kwargs.items() if value is not None}}
        return await call_with_provider_keys(
            "openai",
            lambda api_key: post_json(
                f"{self.base_url}/chat/completions",
                {"Authorization": f"Bearer {api_key}"},
                payload,
            ),
        )

    async def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        payload = {"model": model, "messages": messages, **{key: value for key, value in kwargs.items() if value is not None}}
        payload.update(stream=True, stream_options={"include_usage": True})
        async for frame in stream_with_provider_keys(
            "openai",
            lambda api_key: post_sse(
                f"{self.base_url}/chat/completions",
                {"Authorization": f"Bearer {api_key}"},
                payload,
            ),
        ):
            if frame["data"] == "[DONE]":
                break
            try:
                chunk = json.loads(frame["data"])
            except ValueError as exc:
                raise ProviderRequestError("OpenAI returned malformed stream data") from exc
            if chunk.get("error"):
                raise ProviderRequestError("OpenAI stream failed")
            if chunk.get("id"):
                yield {"type": "start", "id": chunk["id"]}
            for choice in chunk.get("choices", []):
                delta = choice.get("delta") or {}
                text = delta.get("content")
                if text:
                    yield {"type": "text", "text": text}
                for tool_call in delta.get("tool_calls", []) or []:
                    yield {"type": "tool_call_delta", "tool_call": tool_call}
                if choice.get("finish_reason"):
                    yield {"type": "finish", "reason": choice["finish_reason"]}
            usage = chunk.get("usage")
            if usage:
                yield {"type": "usage", "input_tokens": usage.get("prompt_tokens", 0), "output_tokens": usage.get("completion_tokens", 0)}

    async def embeddings(self, model: str, input: str | list[str]) -> dict[str, Any]:
        payload = {"model": model, "input": input}
        return await call_with_provider_keys(
            "openai",
            lambda api_key: post_json(
                f"{self.base_url}/embeddings",
                {"Authorization": f"Bearer {api_key}"},
                payload,
            ),
        )

    async def list_models(self) -> list[str]:
        return ["gpt-5"]

    async def health_check(self) -> bool:
        return True
