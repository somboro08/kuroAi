from typing import Any
from fastapi import HTTPException, status
from app.providers.errors import ProviderConfigurationError, ProviderError, ProviderRequestError
from app.providers.registry import provider_registry
from app.schemas.embeddings import EmbeddingsRequest

async def create_embeddings(data: EmbeddingsRequest) -> dict[str, Any]:
    try:
        provider = provider_registry.get_provider(data.model)
        result = await provider.embeddings(data.model, data.input)
    except NotImplementedError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Embeddings are not supported for this model") from exc
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ProviderRequestError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI provider request failed") from exc
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    result.setdefault("object", "list")
    result.setdefault("model", data.model)
    result.setdefault("usage", {"prompt_tokens": 0, "total_tokens": 0})
    return result
