import asyncio
import json
import logging
from decimal import Decimal
from collections.abc import AsyncIterator
from contextlib import aclosing
from time import perf_counter, time
from typing import Any
from uuid import uuid4
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.auth import Organization, Project, User
from app.core.config import get_settings
from app.services.model_capabilities import require_active_catalog_model, require_model_capability
from app.providers.errors import ProviderConfigurationError, ProviderError, ProviderRequestError
from app.providers.registry import provider_registry
from app.providers.registry import provider_name_for_model
from app.schemas.chat import ChatCompletionRequest
from app.services.usage import record_usage
from app.services.resilience import check_provider_circuit, record_provider_failure, record_provider_success
from app.services.agent_tasks import reserve_agent_task_iteration, settle_agent_task_iteration
from app.services.model_routing import resolve_chat_model
from app.services.model_fallback import resolve_fallback_model
from app.services.provider_concurrency import provider_concurrency_slot
from app.services.response_cache import build_chat_cache_key, get_cached_chat_completion, set_cached_chat_completion
from app.services.wallet import actual_chat_cost, estimate_chat_cost, get_or_create_wallet, release_wallet_reservation, reserve_wallet_funds, resolve_organization, settle_wallet_reservation

logger = logging.getLogger(__name__)


async def stream_chat_completion(db: Session, user: User, data: ChatCompletionRequest, api_key_id=None, authenticated_project_id=None) -> AsyncIterator[str]:
    if data.cache:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Exact response caching is only available for non-streaming completions")
    project_id = data.project_id or authenticated_project_id
    if project_id is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A project is required for usage tracking and wallet billing")
    if data.project_id is not None and authenticated_project_id is not None and data.project_id != authenticated_project_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key is scoped to another project")
    if project_id is not None and db.scalar(select(Project).join(Organization).where(Project.id == project_id, Organization.owner_id == user.id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    uses_tools = bool(data.tools) or any(message.role == "tool" or bool(message.tool_calls) for message in data.messages)
    routing_tools = data.tools or ([{"type": "function"}] if uses_tools else None)
    model_slug = resolve_chat_model(db, data.model, data.messages, routing_tools, data.stream)
    catalog_model = require_active_catalog_model(db, model_slug)
    require_model_capability(catalog_model, "supports_chat")
    if data.stream:
        require_model_capability(catalog_model, "supports_streaming")
    if uses_tools:
        require_model_capability(catalog_model, "supports_tools")
    try:
        provider_name = provider_name_for_model(model_slug)
        provider = provider_registry.get_provider(model_slug)
        provider_name = provider.name
        if uses_tools and not provider.supports_tool_calling:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The configured provider adapter does not support tool calling")
        await check_provider_circuit(provider_name)
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    organization = None
    if project_id is not None:
        organization = resolve_organization(db, user, project_id)
        get_or_create_wallet(db, organization.id)
        estimated_cost = estimate_chat_cost(db, model_slug, provider_name, [(message.content or "") for message in data.messages], data.max_tokens)
        wallet_reservation_reference = f"usage_{uuid4().hex}"
        reserve_wallet_funds(db, organization.id, estimated_cost, wallet_reservation_reference, {"model": model_slug, "provider": provider_name, "kind": "chat_stream"})

    task_reserved_cost = Decimal("0")
    if data.agent_task_id is not None:
        try:
            task_reserved_cost = reserve_agent_task_iteration(db, user, project_id, data.agent_task_id, estimated_cost)
        except Exception:
            if organization is not None:
                release_wallet_reservation(db, wallet_reservation_reference, {"reason": "agent_budget_reservation_failed"})
            raise

    messages = [message.model_dump(exclude_none=True) for message in data.messages]
    started_at = perf_counter()
    created = int(time())
    completion_id = f"chatcmpl-kuro-{uuid4().hex}"
    input_tokens = output_tokens = 0
    tool_call_indices: set[int] = set()
    actual_amount = Decimal("0")
    request_status = "error"
    base = {"id": completion_id, "object": "chat.completion.chunk", "created": created, "model": model_slug}

    def sse(payload: dict[str, Any]) -> str:
        return f"data: {json.dumps(payload, separators=(',', ':'))}\n\n"

    async def limited_provider_stream() -> AsyncIterator[dict[str, Any]]:
        async with provider_concurrency_slot(provider_name):
            async with aclosing(provider.stream_chat(model=model_slug, messages=messages, temperature=data.temperature, max_tokens=data.max_tokens, tools=data.tools, tool_choice=data.tool_choice)) as provider_events:
                async for provider_event in provider_events:
                    yield provider_event

    async def events() -> AsyncIterator[str]:
        nonlocal completion_id, input_tokens, output_tokens, request_status, actual_amount
        role_sent = False
        try:
            async with aclosing(limited_provider_stream()) as provider_events:
                async for event in provider_events:
                    event_type = event.get("type")
                    if event_type == "start" and event.get("id"):
                        completion_id = str(event["id"])
                        base["id"] = completion_id
                    if not role_sent:
                        yield sse({**base, "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]})
                        role_sent = True
                    if event_type == "text" and event.get("text"):
                        yield sse({**base, "choices": [{"index": 0, "delta": {"content": event["text"]}, "finish_reason": None}]})
                    elif event_type == "tool_call_delta":
                        tool_call = event["tool_call"]
                        if tool_call.get("id") and isinstance(tool_call.get("index"), int):
                            tool_call_indices.add(tool_call["index"])
                        yield sse({**base, "choices": [{"index": 0, "delta": {"tool_calls": [tool_call]}, "finish_reason": None}]})
                    elif event_type == "usage":
                        input_tokens = int(event.get("input_tokens", input_tokens) or 0)
                        output_tokens = int(event.get("output_tokens", output_tokens) or 0)
                    elif event_type == "finish":
                        finish_reason = str(event.get("reason") or "stop")
                        yield sse({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}]})
            if not role_sent:
                yield sse({**base, "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]})
            request_status = "success"
            await record_provider_success(provider_name)
            if input_tokens or output_tokens:
                yield sse({**base, "choices": [], "usage": {"prompt_tokens": input_tokens, "completion_tokens": output_tokens, "total_tokens": input_tokens + output_tokens}})
        except asyncio.CancelledError:
            request_status = "cancelled"
            raise
        except ProviderConfigurationError as exc:
            yield sse({"error": {"message": str(exc), "type": "provider_configuration_error"}})
        except ProviderRequestError as exc:
            await record_provider_failure(provider_name, exc)
            yield sse({"error": {"message": "AI provider request failed", "type": "provider_error"}})
        except Exception:
            logger.exception("Unexpected error while streaming a provider response")
            yield sse({"error": {"message": "AI provider stream failed", "type": "provider_error"}})
        finally:
            if request_status == "success" and organization is not None:
                try:
                    actual_amount = actual_chat_cost(db, model_slug, provider_name, input_tokens, output_tokens)
                except Exception:
                    db.rollback()
                    logger.exception("Failed to calculate streamed usage cost")
            try:
                record_usage(
                    db, api_key_id=api_key_id, project_id=project_id, model=model_slug, provider=provider_name,
                    input_tokens=input_tokens, output_tokens=output_tokens,
                    latency_ms=int((perf_counter() - started_at) * 1000), status=request_status,
                    agent_task_id=data.agent_task_id, tool_calls_count=len(tool_call_indices),
                )
            except Exception:
                db.rollback()
                logger.exception("Failed to persist streamed usage")
            if organization is not None:
                try:
                    settle_wallet_reservation(
                        db, wallet_reservation_reference,
                        actual_amount if request_status == "success" else Decimal("0"),
                        {"model": model_slug, "provider": provider_name, "request_status": request_status},
                    )
                except Exception:
                    db.rollback()
                    logger.exception("Failed to settle streamed wallet reservation")
            if data.agent_task_id is not None and task_reserved_cost > 0:
                try:
                    settle_agent_task_iteration(db, data.agent_task_id, task_reserved_cost, actual_amount if request_status == "success" else Decimal("0"))
                except Exception:
                    db.rollback()
                    logger.exception("Failed to settle agent task budget")
        if request_status != "cancelled":
            yield "data: [DONE]\n\n"

    return events()

async def create_chat_completion(db: Session, user: User, data: ChatCompletionRequest, api_key_id=None, authenticated_project_id=None) -> dict[str, Any]:
    project_id = data.project_id or authenticated_project_id
    if project_id is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A project is required for usage tracking and wallet billing")
    if data.project_id is not None and authenticated_project_id is not None and data.project_id != authenticated_project_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key is scoped to another project")
    if project_id is not None and db.scalar(select(Project).join(Organization).where(Project.id == project_id, Organization.owner_id == user.id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    uses_tools = bool(data.tools) or any(message.role == "tool" or bool(message.tool_calls) for message in data.messages)
    routing_tools = data.tools or ([{"type": "function"}] if uses_tools else None)
    model_slug = resolve_chat_model(db, data.model, data.messages, routing_tools, data.stream)
    fallback_slug = resolve_fallback_model(db, model_slug, routing_tools, data.stream)
    catalog_model = require_active_catalog_model(db, model_slug)
    require_model_capability(catalog_model, "supports_chat")
    if uses_tools:
        require_model_capability(catalog_model, "supports_tools")
    if data.stream:
        require_model_capability(catalog_model, "supports_streaming")
    try:
        provider_name = provider_name_for_model(model_slug)
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if project_id is not None:
        organization = resolve_organization(db, user, project_id)
        wallet = get_or_create_wallet(db, organization.id)
        estimated_cost = estimate_chat_cost(db, model_slug, provider_name, [(message.content or "") for message in data.messages], data.max_tokens)
        fallback_estimated_cost = estimated_cost
        if fallback_slug is not None:
            fallback_provider_name = provider_name_for_model(fallback_slug)
            fallback_estimated_cost = estimate_chat_cost(db, fallback_slug, fallback_provider_name, [(message.content or "") for message in data.messages], data.max_tokens)
        estimated_cost = max(estimated_cost, fallback_estimated_cost)

    messages = [message.model_dump(exclude_none=True) for message in data.messages]
    cache_key = None
    if data.cache:
        settings = get_settings()
        if not settings.response_cache_enabled:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Exact response caching is disabled")
        if data.temperature != 0 or data.stream or uses_tools or any(message.role not in {"system", "user"} for message in data.messages):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Exact caching requires temperature=0, non-streaming text-only messages and no tools")
        cache_key = build_chat_cache_key(project_id, f"{data.model}:{model_slug}", messages, data.max_tokens)
        cached_result = await get_cached_chat_completion(cache_key)
        if cached_result is not None:
            if data.agent_task_id is not None:
                reserve_agent_task_iteration(db, user, project_id, data.agent_task_id, Decimal("0"))
            cached_usage = cached_result.get("usage") or {}
            cached_model = cached_result.get("model", model_slug)
            cached_provider = provider_name_for_model(cached_model)
            record_usage(
                db, api_key_id=api_key_id, project_id=project_id, model=cached_model,
                provider=cached_provider, input_tokens=int(cached_usage.get("prompt_tokens", 0)),
                output_tokens=int(cached_usage.get("completion_tokens", 0)), latency_ms=0, status="success",
                agent_task_id=data.agent_task_id, cache_hit=True,
            )
            cached_result["id"] = f"chatcmpl-kuro-cache-{uuid4().hex}"
            cached_result["created"] = int(time())
            if not isinstance(cached_result.get("usage"), dict):
                cached_result["usage"] = {}
            cached_result["usage"]["cache_hit"] = True
            return cached_result

    wallet_reservation_reference = f"usage_{uuid4().hex}"
    reserve_wallet_funds(db, organization.id, estimated_cost, wallet_reservation_reference, {"model": model_slug, "provider": provider_name, "kind": "chat"})
    task_reserved_cost = Decimal("0")
    if data.agent_task_id is not None:
        try:
            task_reserved_cost = reserve_agent_task_iteration(db, user, project_id, data.agent_task_id, estimated_cost)
        except Exception:
            release_wallet_reservation(db, wallet_reservation_reference, {"reason": "agent_budget_reservation_failed"})
            raise
    started_at = perf_counter()
    result: dict[str, Any] = {}
    actual_amount = Decimal("0")
    tool_calls_count = 0
    request_status = "error"
    try:
        provider = provider_registry.get_provider(model_slug)
        provider_name = provider.name
        if uses_tools and not provider.supports_tool_calling:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The configured provider adapter does not support tool calling")
        try:
            await check_provider_circuit(provider_name)
        except HTTPException as circuit_error:
            if circuit_error.status_code != status.HTTP_503_SERVICE_UNAVAILABLE or fallback_slug is None:
                raise
            model_slug = fallback_slug
            provider = provider_registry.get_provider(model_slug)
            provider_name = provider.name
            await check_provider_circuit(provider_name)

        try:
            async with provider_concurrency_slot(provider_name):
                result = await provider.chat(model=model_slug, messages=[message.model_dump(exclude_none=True) for message in data.messages], temperature=data.temperature, max_tokens=data.max_tokens, tools=data.tools, tool_choice=data.tool_choice)
        except ProviderRequestError as primary_error:
            await record_provider_failure(provider_name, primary_error)
            retryable = primary_error.status_code is None or primary_error.status_code == 429 or primary_error.status_code >= 500
            if fallback_slug is None or not retryable or model_slug == fallback_slug:
                raise
            model_slug = fallback_slug
            provider = provider_registry.get_provider(model_slug)
            provider_name = provider.name
            if uses_tools and not provider.supports_tool_calling:
                raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured fallback provider does not support the requested tool protocol")
            await check_provider_circuit(provider_name)
            async with provider_concurrency_slot(provider_name):
                result = await provider.chat(model=model_slug, messages=[message.model_dump(exclude_none=True) for message in data.messages], temperature=data.temperature, max_tokens=data.max_tokens, tools=data.tools, tool_choice=data.tool_choice)
        request_status = "success"
        tool_calls_count = len(((result.get("choices") or [{}])[0].get("message") or {}).get("tool_calls") or [])
        await record_provider_success(provider_name)
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ProviderRequestError as exc:
        await record_provider_failure(provider_name, exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI provider request failed") from exc
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    finally:
        usage = result.get("usage", {})
        if request_status == "success" and project_id is not None:
            try:
                actual_amount = actual_chat_cost(db, model_slug, provider_name, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)))
            except Exception:
                db.rollback()
                logger.exception("Failed to calculate chat usage cost")
        try:
            record_usage(
                db, api_key_id=api_key_id, project_id=project_id, model=model_slug, provider=provider_name,
                input_tokens=int(usage.get("prompt_tokens", 0)), output_tokens=int(usage.get("completion_tokens", 0)),
                latency_ms=int((perf_counter() - started_at) * 1000), status=request_status,
                agent_task_id=data.agent_task_id, tool_calls_count=tool_calls_count,
            )
        except Exception:
            db.rollback()
            logger.exception("Failed to persist chat usage")
        if project_id is not None:
            try:
                settle_wallet_reservation(
                    db, wallet_reservation_reference,
                    actual_amount if request_status == "success" else Decimal("0"),
                    {"model": model_slug, "provider": provider_name, "request_status": request_status},
                )
            except Exception:
                db.rollback()
                logger.exception("Failed to settle chat wallet reservation")
        if data.agent_task_id is not None and task_reserved_cost > 0:
            try:
                settle_agent_task_iteration(db, data.agent_task_id, task_reserved_cost, actual_amount if request_status == "success" else Decimal("0"))
            except Exception:
                db.rollback()
                logger.exception("Failed to settle agent task budget")
    result.setdefault("id", f"chatcmpl-kuro-{int(time() * 1000)}")
    result["created"] = int(time())
    result["model"] = model_slug
    result.setdefault("usage", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
    if cache_key is not None and request_status == "success":
        await set_cached_chat_completion(cache_key, result)
    return result
