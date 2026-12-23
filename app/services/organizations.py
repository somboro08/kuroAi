from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.auth import Organization, User
from app.models.wallet import Wallet
from app.schemas.organization import OrganizationCreate, OrganizationUpdate

def ensure_default_organization(db: Session, user: User) -> Organization:
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    organization = db.scalar(select(Organization).where(Organization.owner_id == user.id).order_by(Organization.created_at.asc()))
    if organization is None:
        organization = Organization(name=f"{user.fullname[:140]} Workspace", owner_id=user.id)
        db.add(organization)
        db.flush()
    wallet = db.scalar(select(Wallet).where(Wallet.organization_id == organization.id))
    if wallet is None:
        db.add(Wallet(organization_id=organization.id))
    db.commit()
    db.refresh(organization)
    return organization

def create_organization(db: Session, user: User, data: OrganizationCreate) -> Organization:
    organization = Organization(name=data.name, owner_id=user.id)
    db.add(organization)
    db.flush()
    db.add(Wallet(organization_id=organization.id))
    db.commit()
    db.refresh(organization)
    return organization

def update_organization(db: Session, user: User, organization_id: UUID, data: OrganizationUpdate) -> Organization:
    organization = get_owned_organization(db, user, organization_id)
    if organization is None:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    organization.name = data.name
    db.commit()
    db.refresh(organization)
    return organization

def list_organizations(db: Session, user: User) -> list[Organization]:
    return list(db.scalars(select(Organization).where(Organization.owner_id == user.id).order_by(Organization.created_at.desc())).all())

def get_owned_organization(db: Session, user: User, organization_id: UUID) -> Organization | None:
    return db.scalar(select(Organization).where(Organization.id == organization_id, Organization.owner_id == user.id))
