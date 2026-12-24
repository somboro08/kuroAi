from collections.abc import AsyncIterator
import asyncio
from typing import Any

import httpx

from app.core.config import get_settings
from app.providers.errors import ProviderRequestError


def _retry_delay(attempt: int, retry_after: str | None = None) -> float:
    if retry_after:
        try:
            return min(10.0, max(0.0, float(retry_after)))
        except ValueError:
            pass
    settings = get_settings()
    return min(5.0, max(0.0, settings.provider_retry_base_seconds) * (2 ** attempt))


def _retryable_status(status_code: int) -> bool:
    return status_code == 429 or status_code >= 500


async def post_json(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float | None = None) -> dict[str, Any]:
    settings = get_settings()
    attempts = max(0, settings.provider_max_retries) + 1
    request_timeout = timeout or settings.provider_timeout_seconds
    last_error: Exception | None = None

    for attempt in range(attempts):
        try:
            async with httpx.AsyncClient(timeout=request_timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                if _retryable_status(response.status_code):
                    error = ProviderRequestError("AI provider temporarily rejected the request", response.status_code)
                    if attempt + 1 < attempts:
                        await asyncio.sleep(_retry_delay(attempt, response.headers.get("Retry-After")))
                        continue
                    raise error
                response.raise_for_status()
                try:
                    return response.json()
                except ValueError as exc:
                    raise ProviderRequestError("AI provider returned invalid JSON", response.status_code) from exc
        except ProviderRequestError as exc:
            last_error = exc
            if exc.status_code is not None and _retryable_status(exc.status_code) and attempt + 1 < attempts:
                continue
            raise
        except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
            last_error = exc
            if attempt + 1 < attempts:
                await asyncio.sleep(_retry_delay(attempt))
                continue
            raise ProviderRequestError("AI provider connection failed") from exc
        except httpx.HTTPError as exc:
            status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            raise ProviderRequestError("AI provider request failed", status_code) from exc

    raise ProviderRequestError("AI provider request failed") from last_error


async def post_sse(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float | None = None) -> AsyncIterator[dict[str, str]]:
    """Retry only before stream data is emitted to avoid duplicate partial output."""
    settings = get_settings()
    attempts = max(0, settings.provider_max_retries) + 1
    request_timeout = timeout or max(settings.provider_timeout_seconds, 300.0)

    for attempt in range(attempts):
        emitted = False
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(request_timeout, connect=15.0)) as client:
                async with client.stream("POST", url, headers={**headers, "Accept": "text/event-stream"}, json=payload) as response:
                    if response.is_error:
                        await response.aread()
                        if _retryable_status(response.status_code) and attempt + 1 < attempts:
                            await asyncio.sleep(_retry_delay(attempt, response.headers.get("Retry-After")))
                            continue
                        raise ProviderRequestError("AI provider stream request failed", response.status_code)

                    event_name = "message"
                    data_lines: list[str] = []
                    async for line in response.aiter_lines():
                        if not line:
                            if data_lines:
                                emitted = True
                                yield {"event": event_name, "data": "\n".join(data_lines)}
                            event_name, data_lines = "message", []
                        elif line.startswith(":"):
                            continue
                        elif line.startswith("event:"):
                            event_name = line[6:].strip()
                        elif line.startswith("data:"):
                            data_lines.append(line[5:].lstrip())
                    if data_lines:
                        yield {"event": event_name, "data": "\n".join(data_lines)}
                    return
        except ProviderRequestError as exc:
            if exc.status_code is not None and _retryable_status(exc.status_code) and attempt + 1 < attempts and not emitted:
                await asyncio.sleep(_retry_delay(attempt))
                continue
            raise
        except httpx.HTTPError as exc:
            if not emitted and attempt + 1 < attempts:
                await asyncio.sleep(_retry_delay(attempt))
                continue
            raise ProviderRequestError("AI provider stream connection failed") from exc
