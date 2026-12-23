import json
from collections.abc import Iterator
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from kuroai.errors import APIConnectionError, APIError, AuthenticationError, RateLimitError


class OpenAIObject(dict):
    """Small attribute-accessible mapping compatible with common OpenAI SDK usage."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


def _object(value):
    if isinstance(value, dict):
        return OpenAIObject({key: _object(item) for key, item in value.items()})
    if isinstance(value, list):
        return [_object(item) for item in value]
    return value


class _Resource:
    def __init__(self, client):
        self._client = client


class ChatCompletions(_Resource):
    def create(self, *, model: str, messages: list[dict], stream: bool = False, **kwargs):
        payload = {"model": model, "messages": messages, **kwargs}
        if stream:
            payload["stream"] = True
            return self._client._stream("/chat/completions", payload)
        return self._client._request("POST", "/chat/completions", payload)


class Embeddings(_Resource):
    def create(self, *, model: str, input: str | list[str], **kwargs):
        return self._client._request("POST", "/embeddings", {"model": model, "input": input, **kwargs})


class Models(_Resource):
    def list(self):
        return self._client._request("GET", "/models")


class _Chat:
    def __init__(self, client):
        self.completions = ChatCompletions(client)


class KuroAI:
    """Synchronous KuroAI API client."""

    def __init__(self, api_key: str, *, base_url: str = "http://localhost:8000/api/v1", timeout: float = 60.0):
        if not api_key:
            raise ValueError("api_key is required")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.chat = _Chat(self)
        self.embeddings = Embeddings(self)
        self.models = Models(self)

    def _request(self, method: str, path: str, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.base_url + path, data=body, method=method, headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return _object(json.loads(response.read()))
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw)
            except ValueError:
                body = {"detail": raw}
            message = body.get("detail", body.get("error", {}).get("message", str(exc))) if isinstance(body, dict) else str(exc)
            error_type = AuthenticationError if exc.code == 401 else RateLimitError if exc.code == 429 else APIError
            raise error_type(str(message), exc.code, body) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise APIConnectionError(str(exc)) from exc

    def _stream(self, path: str, payload: dict) -> Iterator[OpenAIObject]:
        body = json.dumps(payload).encode()
        request = Request(self.base_url + path, data=body, method="POST", headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json", "Accept": "text/event-stream"})
        try:
            response = urlopen(request, timeout=self.timeout)
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(raw)
            except ValueError:
                detail = {"detail": raw}
            error_type = AuthenticationError if exc.code == 401 else RateLimitError if exc.code == 429 else APIError
            raise error_type(str(detail.get("detail", str(exc))), exc.code, detail) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise APIConnectionError(str(exc)) from exc
        with response:
            data_lines = []
            try:
                for raw_line in response:
                    line = raw_line.decode("utf-8").rstrip("\r\n")
                    if not line:
                        if data_lines:
                            data = "\n".join(data_lines)
                            data_lines.clear()
                            if data == "[DONE]":
                                return
                            try:
                                parsed = json.loads(data)
                            except ValueError as exc:
                                raise APIError("Invalid JSON in streaming response") from exc
                            if isinstance(parsed, dict) and parsed.get("error"):
                                error = parsed["error"]
                                raise APIError(error.get("message", "Streaming request failed"), body=parsed)
                            yield _object(parsed)
                    elif line.startswith("data:"):
                        data_lines.append(line[5:].lstrip())
            except (URLError, TimeoutError, OSError) as exc:
                raise APIConnectionError(str(exc)) from exc


__all__ = ["KuroAI"]
