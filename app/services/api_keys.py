import hashlib
import secrets
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.models.auth import ApiKey, Organization, Project, User
from app.schemas.api_key import ApiKeyCreate

def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

def create_api_key(db: Session, user: User, data: ApiKeyCreate) -> tuple[ApiKey, str]:
    project = db.scalar(select(Project).join(Organization).where(Project.id == data.project_id, Organization.owner_id == user.id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    raw_key = f"kuro_sk_live_{secrets.token_urlsafe(32)}"
    key = ApiKey(project_id=project.id, name=data.name, key_prefix=raw_key[:20], hashed_key=hash_api_key(raw_key))
    db.add(key)
    db.commit()
    db.refresh(key)
    return key, raw_key

def list_api_keys(db: Session, user: User) -> list[ApiKey]:
    return list(db.scalars(select(ApiKey).join(Project).join(Organization).where(Organization.owner_id == user.id).order_by(ApiKey.created_at.desc())).all())

def delete_api_key(db: Session, user: User, key_id: UUID) -> None:
    key = db.scalar(select(ApiKey).join(Project).join(Organization).where(ApiKey.id == key_id, Organization.owner_id == user.id))
    if key is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    key.is_active = False
    db.commit()
