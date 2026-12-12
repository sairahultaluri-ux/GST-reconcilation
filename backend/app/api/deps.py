from typing import Callable, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.models.client import Client, ClientGstin
from app.models.user import User, UserClientAccess

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise credentials_exc
        user_id = int(payload.get("sub"))
    except Exception:
        raise credentials_exc

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise credentials_exc
    return user


def require_roles(*roles: str) -> Callable:
    def _guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation requires one of roles: {', '.join(roles)}",
            )
        return current_user

    return _guard


def assert_client_access(
    db: Session,
    user: User,
    client_id: int,
    *,
    require_edit: bool = False,
    require_review: bool = False,
) -> Client:
    client = db.query(Client).filter(Client.id == client_id, Client.is_active.is_(True)).first()
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")

    if user.role == "admin":
        return client

    access: Optional[UserClientAccess] = (
        db.query(UserClientAccess)
        .filter(UserClientAccess.user_id == user.id, UserClientAccess.client_id == client_id)
        .first()
    )
    if not access:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not assigned to this client workspace",
        )
    if require_edit and not access.can_edit:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Edit permission required for this client")
    if require_review and not (access.can_review or user.role == "reviewer"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Reviewer permission required for this client")
    return client


def assert_gstin_access(
    db: Session,
    user: User,
    gstin_id: int,
    *,
    require_edit: bool = False,
    require_review: bool = False,
) -> ClientGstin:
    gstin = db.query(ClientGstin).filter(ClientGstin.id == gstin_id, ClientGstin.is_active.is_(True)).first()
    if not gstin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client GSTIN not found")
    assert_client_access(db, user, gstin.client_id, require_edit=require_edit, require_review=require_review)
    return gstin
