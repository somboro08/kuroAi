from fastapi import APIRouter
from app.api.dependencies import CurrentPrincipal, DbSession
from app.schemas.embeddings import EmbeddingsRequest, EmbeddingsResponse
from app.services.embeddings import create_embeddings

router = APIRouter(prefix="/embeddings", tags=["embeddings"])


@router.post("", response_model=EmbeddingsResponse, summary="Create billable embeddings")
async def embeddings(data: EmbeddingsRequest, principal: CurrentPrincipal, db: DbSession) -> EmbeddingsResponse:
    return await create_embeddings(db, principal, data)
