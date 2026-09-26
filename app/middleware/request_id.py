from uuid import uuid4
from starlette.types import ASGIApp, Message, Receive, Scope, Send

class RequestIDMiddleware:
    """Attach a correlation ID to HTTP responses."""
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = next((value.decode() for key, value in scope.get("headers", []) if key == b"x-request-id"), str(uuid4()))
        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + [(b"x-request-id", request_id.encode())]
            await send(message)
        await self.app(scope, receive, send_with_id)
