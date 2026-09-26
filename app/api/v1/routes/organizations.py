from fastapi import APIRouter
from app.api.dependencies import CurrentUser, DbSession
from app.schemas.organization import OrganizationCreate, OrganizationResponse
from app.services.organizations import create_organization, list_organizations

router = APIRouter(prefix="/organizations", tags=["organizations"])

@router.post("", response_model=OrganizationResponse, status_code=201, summary="Create an organization")
def create(data: OrganizationCreate, user: CurrentUser, db: DbSession) -> OrganizationResponse:
    return create_organization(db, user, data)

@router.get("", response_model=list[OrganizationResponse], summary="List owned organizations")
def list_all(user: CurrentUser, db: DbSession) -> list[OrganizationResponse]:
    return list_organizations(db, user)
