from typing import Any
from app.core.config import get_settings
from app.providers.base import BaseProvider
from app.providers.errors import ProviderConfigurationError
from app.providers.http import post_json

class OpenAIProvider(BaseProvider):
    name = "openai"

    def __init__(self) -> None:
        settings = get_settings()
        if settings.openai_api_key is None:
            raise ProviderConfigurationError("OPENAI_API_KEY is not configured")
        self.api_key = settings.openai_api_key.get_secret_value()
        self.base_url = settings.openai_base_url.rstrip("/")

    async def chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        payload = {"model": model, "messages": messages, **{key: value for key, value in kwargs.items() if value is not None}}
        return await post_json(f"{self.base_url}/chat/completions", {"Authorization": f"Bearer {self.api_key}"}, payload)

    async def embeddings(self, model: str, input: str | list[str]) -> dict[str, Any]:
        return await post_json(f"{self.base_url}/embeddings", {"Authorization": f"Bearer {self.api_key}"}, {"model": model, "input": input})

    async def list_models(self) -> list[str]:
        return ["gpt-5"]

    async def health_check(self) -> bool:
        return True
