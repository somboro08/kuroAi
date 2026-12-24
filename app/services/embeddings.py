from math import ceil
from time import perf_counter
from uuid import uuid4
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import RequestPrincipal
from app.models.auth import Organization, Project
from app.services.model_capabilities import require_active_catalog_model, require_model_capability
from app.providers.errors import ProviderConfigurationError, ProviderError, ProviderRequestError
from app.providers.registry import provider_registry
from app.schemas.embeddings import EmbeddingsRequest
from app.services.usage import record_usage
from app.services.resilience import check_provider_circuit, record_provider_failure, record_provider_success
from app.services.provider_concurrency import provider_concurrency_slot
from app.services.wallet import (
    estimate_embedding_cost,
    release_wallet_reservation,
    reserve_wallet_funds,
    settle_wallet_reservation,
    get_or_create_wallet,
    resolve_organization,
)


def _estimated_input_tokens(value: str | list[str]) -> int:
    text_length = len(value) if isinstance(value, str) else sum(len(item) for item in value)
    return max(1, ceil(text_length / 4))


async def create_embeddings(db: Session, principal: RequestPrincipal, data: EmbeddingsRequest) -> dict[str, Any]:
    project_id = data.project_id or principal.project_id
    if project_id is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A project is required for usage tracking and wallet billing")
    if data.project_id is not None and principal.project_id is not None and data.project_id != principal.project_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key is scoped to another project")
    if db.scalar(
        select(Project).join(Organization).where(
            Project.id == project_id,
            Organization.owner_id == principal.user.id,
        )
    ) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    catalog_model = require_active_catalog_model(db, data.model)
    require_model_capability(catalog_model, "supports_embeddings")

    try:
        provider = provider_registry.get_provider(data.model)
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    organization = resolve_organization(db, principal.user, project_id)
    wallet = get_or_create_wallet(db, organization.id)
    estimated_tokens = _estimated_input_tokens(data.input)
    estimated_cost = estimate_embedding_cost(db, data.model, provider.name, estimated_tokens)
    await check_provider_circuit(provider.name)
    reservation_reference = f"embedding_{uuid4().hex}"
    reserve_wallet_funds(
        db, organization.id, estimated_cost, reservation_reference,
        {"model": data.model, "provider": provider.name, "kind": "embedding"},
    )
    started_at = perf_counter()
    try:
        async with provider_concurrency_slot(provider.name):
            result = await provider.embeddings(data.model, data.input)
    except NotImplementedError as exc:
        release_wallet_reservation(db, reservation_reference, {"reason": "unsupported_embeddings"})
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Embeddings are not supported for this provider or model") from exc
    except ProviderConfigurationError as exc:
        release_wallet_reservation(db, reservation_reference, {"reason": "provider_configuration_error"})
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ProviderRequestError as exc:
        release_wallet_reservation(db, reservation_reference, {"reason": "provider_request_error"})
        await record_provider_failure(provider.name, exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI provider request failed") from exc
    except ProviderError as exc:
        release_wallet_reservation(db, reservation_reference, {"reason": "provider_error"})
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception:
        release_wallet_reservation(db, reservation_reference, {"reason": "unexpected_provider_error"})
        raise

    try:
        await record_provider_success(provider.name)
    except Exception:
        pass
    usage = result.get("usage") or {}
    input_tokens = int(usage.get("prompt_tokens") or usage.get("total_tokens") or estimated_tokens)
    actual_cost = estimate_embedding_cost(db, data.model, provider.name, max(1, input_tokens))
    try:
        record_usage(
            db,
            api_key_id=principal.api_key.id if principal.api_key else None,
            project_id=project_id,
            model=data.model,
            provider=provider.name,
            input_tokens=input_tokens,
            output_tokens=0,
            latency_ms=int((perf_counter() - started_at) * 1000),
            status="success",
        )
    except Exception:
        db.rollback()
    settle_wallet_reservation(
        db,
        reservation_reference,
        actual_cost,
        {"model": data.model, "provider": provider.name, "input_tokens": input_tokens},
    )
    result.setdefault("object", "list")
    result.setdefault("model", data.model)
    result.setdefault("usage", {"prompt_tokens": input_tokens, "total_tokens": input_tokens})
    return result
