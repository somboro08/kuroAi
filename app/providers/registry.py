from collections.abc import Callable

from app.providers.anthropic import AnthropicProvider
from app.providers.base import BaseProvider
from app.providers.errors import ProviderError
from app.providers.gemini import GeminiProvider
from app.providers.openai import OpenAIProvider

ProviderFactory = Callable[[], BaseProvider]

class ProviderRegistry:
    """Resolve a model slug to its provider adapter."""

    def __init__(self) -> None:
        self._factories: dict[str, ProviderFactory] = {
            "gpt-5": OpenAIProvider,
            "claude-sonnet-4": AnthropicProvider,
            "gemini-2.5-flash": GeminiProvider,
        }

    def get_provider(self, model: str) -> BaseProvider:
        factory = self._factories.get(model)
        if factory is None:
            if model.startswith(("gpt-", "o1-", "o3-", "text-embedding-")):
                factory = OpenAIProvider
            elif model.startswith("claude-"):
                factory = AnthropicProvider
            elif model.startswith("gemini-"):
                factory = GeminiProvider
        if factory is None:
            raise ProviderError(f"Unsupported model: {model}")
        return factory()

provider_registry = ProviderRegistry()

def provider_name_for_model(model: str) -> str:
    if model.startswith(("gpt-", "o1-", "o3-", "text-embedding-")):
        return "openai"
    if model.startswith("claude-"):
        return "anthropic"
    if model.startswith("gemini-"):
        return "gemini"
    raise ProviderError(f"Unsupported model: {model}")
