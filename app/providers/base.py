from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

class BaseProvider(ABC):
    name: str = "base"
    supports_tool_calling: bool = False

    @abstractmethod
    async def chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        """Yield normalized start, text, usage and finish events."""
        raise NotImplementedError

    @abstractmethod
    async def embeddings(self, model: str, input: str | list[str]) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    async def list_models(self) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> bool:
        raise NotImplementedError
