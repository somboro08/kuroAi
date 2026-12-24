from fastapi import APIRouter
from uuid import UUID
from app.api.dependencies import CurrentUser, DbSession
from app.schemas.organization import OrganizationCreate, OrganizationResponse, OrganizationUpdate
from app.services.organizations import create_organization, list_organizations, update_organization

router = APIRouter(prefix="/organizations", tags=["organizations"])

@router.post("", response_model=OrganizationResponse, status_code=201, summary="Create an organization")
def create(data: OrganizationCreate, user: CurrentUser, db: DbSession) -> OrganizationResponse:
    return create_organization(db, user, data)

@router.patch("/{organization_id}", response_model=OrganizationResponse, summary="Rename an owned organization")
def update(organization_id: UUID, data: OrganizationUpdate, user: CurrentUser, db: DbSession) -> OrganizationResponse:
    return update_organization(db, user, organization_id, data)

@router.get("", response_model=list[OrganizationResponse], summary="List owned organizations")
def list_all(user: CurrentUser, db: DbSession) -> list[OrganizationResponse]:
    return list_organizations(db, user)
