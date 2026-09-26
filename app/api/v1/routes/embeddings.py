from fastapi import APIRouter
from app.api.dependencies import CurrentPrincipal
from app.schemas.embeddings import EmbeddingsRequest, EmbeddingsResponse
from app.services.embeddings import create_embeddings

router = APIRouter(prefix="/embeddings", tags=["embeddings"])

@router.post("", response_model=EmbeddingsResponse, summary="Create embeddings")
async def embeddings(data: EmbeddingsRequest, _: CurrentPrincipal) -> EmbeddingsResponse:
    return await create_embeddings(data)
