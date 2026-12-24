from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models.auth import Organization, Project, User
from app.models.base import Base
from app.schemas.organization import OrganizationUpdate
from app.schemas.project import ProjectUpdate
from app.services.organizations import update_organization
from app.services.projects import update_project


def setup_database():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_owner_can_update_project_and_organization():
    engine = setup_database()
    with Session(engine) as db:
        owner = User(fullname="Owner", email="owner@example.test", password_hash="unused")
        db.add(owner)
        db.commit()
        organization = Organization(name="Old workspace", owner_id=owner.id)
        db.add(organization)
        db.commit()
        project = Project(organization_id=organization.id, name="Old project", description="Old description")
        db.add(project)
        db.commit()

        updated_project = update_project(db, owner, project.id, ProjectUpdate(name="New project", description=None))
        updated_organization = update_organization(db, owner, organization.id, OrganizationUpdate(name="New workspace"))

        assert updated_project.name == "New project"
        assert updated_project.description is None
        assert updated_organization.name == "New workspace"


def test_user_cannot_update_another_users_project_or_organization():
    engine = setup_database()
    with Session(engine) as db:
        owner = User(fullname="Owner", email="owner@example.test", password_hash="unused")
        other = User(fullname="Other", email="other@example.test", password_hash="unused")
        db.add_all([owner, other])
        db.commit()
        organization = Organization(name="Private workspace", owner_id=owner.id)
        db.add(organization)
        db.commit()
        project = Project(organization_id=organization.id, name="Private project")
        db.add(project)
        db.commit()

        try:
            update_project(db, other, project.id, ProjectUpdate(name="Stolen"))
            assert False, "Expected project ownership check to reject the update"
        except HTTPException as error:
            assert error.status_code == 404

        try:
            update_organization(db, other, organization.id, OrganizationUpdate(name="Stolen"))
            assert False, "Expected organization ownership check to reject the update"
        except HTTPException as error:
            assert error.status_code == 404
