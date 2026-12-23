from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.auth import Organization, Project, User
from app.schemas.project import ProjectCreate, ProjectUpdate

def create_project(db: Session, user: User, data: ProjectCreate) -> Project:
    organization = db.scalar(select(Organization).where(Organization.id == data.organization_id, Organization.owner_id == user.id))
    if organization is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    project = Project(organization_id=organization.id, name=data.name, description=data.description)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project

def update_project(db: Session, user: User, project_id, data: ProjectUpdate) -> Project:
    project = db.scalar(select(Project).join(Organization).where(Project.id == project_id, Organization.owner_id == user.id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes and not changes["name"]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Project name cannot be empty")
    for field, value in changes.items():
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return project

def list_projects(db: Session, user: User) -> list[Project]:
    return list(db.scalars(select(Project).join(Organization).where(Organization.owner_id == user.id).order_by(Project.created_at.desc())).all())
