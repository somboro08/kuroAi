from uuid import UUID
from fastapi import APIRouter, Response, status
from app.api.dependencies import CurrentUser, DbSession
from app.schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyResponse
from app.services.api_keys import create_api_key, delete_api_key, list_api_keys

router = APIRouter(prefix="/api-keys", tags=["api-keys"])

@router.post("", response_model=ApiKeyCreated, status_code=201, summary="Generate an API key")
def create(data: ApiKeyCreate, user: CurrentUser, db: DbSession) -> ApiKeyCreated:
    key, raw_key = create_api_key(db, user, data)
    return ApiKeyCreated.model_validate({**key.__dict__, "key": raw_key})

@router.get("", response_model=list[ApiKeyResponse], summary="List API keys without secrets")
def list_all(user: CurrentUser, db: DbSession) -> list[ApiKeyResponse]:
    return list_api_keys(db, user)

@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke an API key")
def revoke(key_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    delete_api_key(db, user, key_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
