from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.auth import Organization, User
from app.models.wallet import Wallet
from app.schemas.organization import OrganizationCreate

def create_organization(db: Session, user: User, data: OrganizationCreate) -> Organization:
    organization = Organization(name=data.name, owner_id=user.id)
    db.add(organization)
    db.flush()
    db.add(Wallet(organization_id=organization.id))
    db.commit()
    db.refresh(organization)
    return organization

def list_organizations(db: Session, user: User) -> list[Organization]:
    return list(db.scalars(select(Organization).where(Organization.owner_id == user.id).order_by(Organization.created_at.desc())).all())

def get_owned_organization(db: Session, user: User, organization_id: UUID) -> Organization | None:
    return db.scalar(select(Organization).where(Organization.id == organization_id, Organization.owner_id == user.id))
