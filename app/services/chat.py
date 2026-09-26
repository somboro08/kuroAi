from time import perf_counter, time
from typing import Any
from uuid import uuid4
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.auth import Organization, Project, User
from app.providers.errors import ProviderConfigurationError, ProviderError, ProviderRequestError
from app.providers.registry import provider_registry
from app.providers.registry import provider_name_for_model
from app.schemas.chat import ChatCompletionRequest
from app.services.usage import record_usage
from app.services.wallet import actual_chat_cost, debit_wallet, estimate_chat_cost, get_or_create_wallet, resolve_organization

async def create_chat_completion(db: Session, user: User, data: ChatCompletionRequest, api_key_id=None, authenticated_project_id=None) -> dict[str, Any]:
    project_id = data.project_id or authenticated_project_id
    if data.project_id is not None and authenticated_project_id is not None and data.project_id != authenticated_project_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key is scoped to another project")
    if project_id is not None and db.scalar(select(Project).join(Organization).where(Project.id == project_id, Organization.owner_id == user.id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    try:
        provider_name = provider_name_for_model(data.model)
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if project_id is not None:
        organization = resolve_organization(db, user, project_id)
        wallet = get_or_create_wallet(db, organization.id)
        estimated_cost = estimate_chat_cost(db, data.model, provider_name, [message.content for message in data.messages], data.max_tokens)
        if wallet.balance_fcfa < estimated_cost:
            raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient wallet balance")
    started_at = perf_counter()
    result: dict[str, Any] = {}
    request_status = "error"
    try:
        provider = provider_registry.get_provider(data.model)
        provider_name = provider.name
        result = await provider.chat(model=data.model, messages=[message.model_dump() for message in data.messages], temperature=data.temperature, max_tokens=data.max_tokens)
        request_status = "success"
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ProviderRequestError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI provider request failed") from exc
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    finally:
        usage = result.get("usage", {})
        try:
            record_usage(db, api_key_id=api_key_id, project_id=project_id, model=data.model, provider=provider_name, input_tokens=int(usage.get("prompt_tokens", 0)), output_tokens=int(usage.get("completion_tokens", 0)), latency_ms=int((perf_counter() - started_at) * 1000), status=request_status)
            if request_status == "success" and project_id is not None:
                amount = actual_chat_cost(db, data.model, provider_name, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)))
                debit_wallet(db, organization.id, amount, f"usage_{uuid4().hex}", {"model": data.model, "provider": provider_name})
        except Exception:
            db.rollback()
    result.setdefault("id", f"chatcmpl-kuro-{int(time() * 1000)}")
    result["created"] = int(time())
    result["model"] = data.model
    result.setdefault("usage", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
    return result
