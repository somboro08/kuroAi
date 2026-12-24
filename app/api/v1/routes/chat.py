from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from uuid import UUID

from app.api.dependencies import CurrentPrincipal, DbSession
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.chat import create_chat_completion, stream_chat_completion
from app.services.rate_limit import enforce_request_limits
from app.schemas.chat_jobs import ChatJobResponse
from app.services.chat_jobs import enqueue_chat_job, get_chat_job

router = APIRouter(prefix="/chat", tags=["chat"])

@router.post("/completions", summary="Create a unified chat completion", responses={200: {"content": {"application/json": {}, "text/event-stream": {}}}})
async def chat_completions(data: ChatCompletionRequest, principal: CurrentPrincipal, db: DbSession):
    await enforce_request_limits(principal, data.project_id, db)
    if data.stream:
        events = await stream_chat_completion(db, principal.user, data, api_key_id=principal.api_key.id if principal.api_key else None, authenticated_project_id=principal.project_id)
        return StreamingResponse(events, media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    result = await create_chat_completion(db, principal.user, data, api_key_id=principal.api_key.id if principal.api_key else None, authenticated_project_id=principal.project_id)
    return result


@router.post("/jobs", response_model=ChatJobResponse, status_code=202, summary="Queue an asynchronous chat completion")
async def create_chat_job(data: ChatCompletionRequest, principal: CurrentPrincipal, db: DbSession) -> ChatJobResponse:
    await enforce_request_limits(principal, data.project_id, db)
    return await enqueue_chat_job(db, principal, data)


@router.get("/jobs/{job_id}", response_model=ChatJobResponse, summary="Inspect an asynchronous chat job")
def read_chat_job(job_id: UUID, principal: CurrentPrincipal, db: DbSession) -> ChatJobResponse:
    return get_chat_job(db, principal.user.id, job_id)
