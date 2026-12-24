from uuid import UUID
from pydantic import BaseModel, Field


class EmbeddingsRequest(BaseModel):
    model: str = Field(min_length=1, max_length=100)
    input: str | list[str]
    project_id: UUID | None = None


class EmbeddingData(BaseModel):
    object: str = "embedding"
    index: int
    embedding: list[float]


class EmbeddingsResponse(BaseModel):
    object: str = "list"
    data: list[EmbeddingData]
    model: str
    usage: dict[str, int] = Field(default_factory=lambda: {"prompt_tokens": 0, "total_tokens": 0})
