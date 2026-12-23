from collections.abc import AsyncIterator
from typing import Any
import httpx
from app.providers.errors import ProviderRequestError

async def post_json(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        detail = getattr(getattr(exc, "response", None), "text", str(exc))
        raise ProviderRequestError(detail) from exc


async def post_sse(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float = 300.0) -> AsyncIterator[dict[str, str]]:
    """Yield parsed SSE frames without collecting the response body."""
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=15.0)) as client:
            async with client.stream("POST", url, headers={**headers, "Accept": "text/event-stream"}, json=payload) as response:
                if response.is_error:
                    await response.aread()
                    raise ProviderRequestError(response.text[:1000])
                event_name = "message"
                data_lines: list[str] = []
                async for line in response.aiter_lines():
                    if not line:
                        if data_lines:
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
    except ProviderRequestError:
        raise
    except httpx.HTTPError as exc:
        raise ProviderRequestError(str(exc)) from exc
