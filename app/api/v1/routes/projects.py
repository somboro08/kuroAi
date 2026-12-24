from uuid import UUID
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from app.api.dependencies import CurrentUser, DbSession
from app.models.auth import Organization, Project
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.schemas.usage import UsageSummaryResponse
from app.services.projects import create_project, list_projects, update_project
from app.services.usage import summarize_usage

router = APIRouter(prefix="/projects", tags=["projects"])

@router.post("", response_model=ProjectResponse, status_code=201, summary="Create a project")
def create(data: ProjectCreate, user: CurrentUser, db: DbSession) -> ProjectResponse:
    return create_project(db, user, data)

@router.get("", response_model=list[ProjectResponse], summary="List owned projects")
def list_all(user: CurrentUser, db: DbSession) -> list[ProjectResponse]:
    return list_projects(db, user)

@router.patch("/{project_id}", response_model=ProjectResponse, summary="Update an owned project")
def update(project_id: UUID, data: ProjectUpdate, user: CurrentUser, db: DbSession) -> ProjectResponse:
    if not data.model_fields_set:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="At least one field is required")
    return update_project(db, user, project_id, data)

@router.get("/{project_id}/analytics", response_model=UsageSummaryResponse, summary="Get project usage analytics")
def analytics(project_id: UUID, user: CurrentUser, db: DbSession) -> UsageSummaryResponse:
    if db.scalar(select(Project).join(Organization).where(Project.id == project_id, Organization.owner_id == user.id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return summarize_usage(db, user, project_id)
