from typing import Annotated
from dataclasses import dataclass
from uuid import UUID
import hashlib

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.auth import ApiKey, Organization, Project, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], db: DbSession) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id = UUID(str(payload.get("sub")))
    except (JWTError, ValueError, TypeError):
        raise credentials_error from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise credentials_error
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

@dataclass(frozen=True)
class RequestPrincipal:
    user: User
    api_key: ApiKey | None = None
    project_id: UUID | None = None

def get_current_principal(token: Annotated[str, Depends(oauth2_scheme)], db: DbSession) -> RequestPrincipal:
    try:
        payload = decode_access_token(token)
        user_id = UUID(str(payload.get("sub")))
        user = db.get(User, user_id)
        if user is not None and user.is_active:
            return RequestPrincipal(user=user)
    except (JWTError, ValueError, TypeError):
        pass

    hashed_key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    row = db.execute(select(ApiKey, User, Project).join(Project, ApiKey.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).join(User, Organization.owner_id == User.id).where(ApiKey.hashed_key == hashed_key, ApiKey.is_active.is_(True))).first()
    if row is None or not row[1].is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials", headers={"WWW-Authenticate": "Bearer"})
    return RequestPrincipal(user=row[1], api_key=row[0], project_id=row[2].id)

CurrentPrincipal = Annotated[RequestPrincipal, Depends(get_current_principal)]


def is_platform_admin(user: User) -> bool:
    from app.core.config import get_settings

    allowed = {
        email.strip().casefold()
        for email in get_settings().admin_emails.split(",")
        if email.strip()
    }
    return bool(allowed) and user.email.casefold() in allowed


def require_platform_admin(user: CurrentUser) -> User:
    if not is_platform_admin(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Platform administrator access required")
    return user
