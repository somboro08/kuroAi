from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from app.api.dependencies import CurrentPrincipal, DbSession
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.chat import create_chat_completion, stream_chat_completion
from app.services.rate_limit import enforce_request_limits

router = APIRouter(prefix="/chat", tags=["chat"])

@router.post("/completions", summary="Create a unified chat completion", responses={200: {"content": {"application/json": {}, "text/event-stream": {}}}})
async def chat_completions(data: ChatCompletionRequest, principal: CurrentPrincipal, db: DbSession):
    await enforce_request_limits(principal, data.project_id)
    if data.stream:
        events = await stream_chat_completion(db, principal.user, data, api_key_id=principal.api_key.id if principal.api_key else None, authenticated_project_id=principal.project_id)
        return StreamingResponse(events, media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    result = await create_chat_completion(db, principal.user, data, api_key_id=principal.api_key.id if principal.api_key else None, authenticated_project_id=principal.project_id)
    return result
