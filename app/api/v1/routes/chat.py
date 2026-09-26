import json
from collections.abc import AsyncIterator
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from app.api.dependencies import CurrentPrincipal, DbSession
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.chat import create_chat_completion

router = APIRouter(prefix="/chat", tags=["chat"])

@router.post("/completions", summary="Create a unified chat completion", responses={200: {"content": {"application/json": {}, "text/event-stream": {}}}})
async def chat_completions(data: ChatCompletionRequest, principal: CurrentPrincipal, db: DbSession):
    result = await create_chat_completion(db, principal.user, data, api_key_id=principal.api_key.id if principal.api_key else None, authenticated_project_id=principal.project_id)
    if not data.stream:
        return result

    async def events() -> AsyncIterator[str]:
        base = {"id": result["id"], "object": "chat.completion.chunk", "created": result["created"], "model": result["model"]}
        content = result["choices"][0]["message"]["content"]
        yield f"data: {json.dumps({**base, 'choices': [{'index': 0, 'delta': {'role': 'assistant'}, 'finish_reason': None}]})}\n\n"
        if content:
            yield f"data: {json.dumps({**base, 'choices': [{'index': 0, 'delta': {'content': content}, 'finish_reason': None}]})}\n\n"
        yield f"data: {json.dumps({**base, 'choices': [{'index': 0, 'delta': {}, 'finish_reason': result['choices'][0].get('finish_reason') or 'stop'}]})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
