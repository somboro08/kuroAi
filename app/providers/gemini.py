import json
from collections.abc import AsyncIterator
from typing import Any
from app.core.config import get_settings
from app.providers.keyring import call_with_provider_keys, stream_with_provider_keys
from app.providers.base import BaseProvider
from app.providers.errors import ProviderRequestError
from app.providers.http import post_json, post_sse

class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.gemini_base_url.rstrip("/")

    async def chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        contents = [{"role": "model" if message["role"] == "assistant" else "user", "parts": [{"text": message["content"]}]} for message in messages]
        payload: dict[str, Any] = {"contents": contents}
        if kwargs.get("temperature") is not None:
            payload["generationConfig"] = {"temperature": kwargs["temperature"]}
        result = await call_with_provider_keys(
            "gemini",
            lambda api_key: post_json(
                f"{self.base_url}/models/{model}:generateContent?key={api_key}",
                {},
                payload,
            ),
        )
        candidate = (result.get("candidates") or [{}])[0]
        text = "".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", []))
        usage = result.get("usageMetadata", {})
        prompt_tokens = usage.get("promptTokenCount", 0)
        completion_tokens = usage.get("candidatesTokenCount", 0)
        return {"id": None, "object": "chat.completion", "model": model, "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": candidate.get("finishReason", "STOP")}], "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "total_tokens": usage.get("totalTokenCount", prompt_tokens + completion_tokens)}}

    async def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        contents = [{"role": "model" if message["role"] == "assistant" else "user", "parts": [{"text": message["content"]}]} for message in messages]
        payload: dict[str, Any] = {"contents": contents}
        if kwargs.get("temperature") is not None:
            payload["generationConfig"] = {"temperature": kwargs["temperature"]}
        async for frame in stream_with_provider_keys(
            "gemini",
            lambda api_key: post_sse(
                f"{self.base_url}/models/{model}:streamGenerateContent?alt=sse&key={api_key}",
                {},
                payload,
            ),
        ):
            try:
                result = json.loads(frame["data"])
            except ValueError as exc:
                raise ProviderRequestError("Gemini returned malformed stream data") from exc
            if result.get("error"):
                raise ProviderRequestError("Gemini stream failed")
            candidate = (result.get("candidates") or [{}])[0]
            for part in candidate.get("content", {}).get("parts", []):
                if part.get("text"):
                    yield {"type": "text", "text": part["text"]}
            finish_reason = candidate.get("finishReason")
            if finish_reason:
                yield {"type": "finish", "reason": "length" if finish_reason == "MAX_TOKENS" else "stop"}
            usage = result.get("usageMetadata", {})
            if usage:
                yield {"type": "usage", "input_tokens": usage.get("promptTokenCount", 0), "output_tokens": usage.get("candidatesTokenCount", 0)}

    async def embeddings(self, model: str, input: str | list[str]) -> dict[str, Any]:
        raise NotImplementedError("Gemini embeddings are not enabled in this interface yet")

    async def list_models(self) -> list[str]:
        return ["gemini-2.5-flash"]

    async def health_check(self) -> bool:
        return True
