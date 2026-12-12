from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.security import hash_password
from app.models.user import User, UserClientAccess
from app.schemas import ClientAccessAssign, UserCreate, UserOut, UserUpdate, UserWithAccessOut
from app.services.audit_service import log_audit

router = APIRouter(prefix="/users", tags=["Team & User Management"])


@router.get("", response_model=List[UserWithAccessOut])
def list_users(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        # Non-admins only see active basic list for assignment dropdowns within their scope, or themselves
        users = db.query(User).filter(User.is_active.is_(True)).order_by(User.id).all()
    else:
        users = db.query(User).order_by(User.id).all()

    out = []
    for u in users:
        cids = [a.client_id for a in u.client_accesses]
        item = UserWithAccessOut(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=u.role,
            is_active=u.is_active,
            created_at=u.created_at,
            client_ids=cids,
        )
        out.append(item)
    return out


@router.post("", response_model=UserWithAccessOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    email_norm = body.email.lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=email_norm,
        full_name=body.full_name.strip(),
        hashed_password=hash_password(body.password),
        role=body.role,
        is_active=True,
    )
    db.add(user)
    db.flush()

    for cid in body.client_ids:
        db.add(
            UserClientAccess(
                user_id=user.id,
                client_id=cid,
                can_edit=True,
                can_review=(body.role in ("reviewer", "admin")),
            )
        )

    log_audit(
        db,
        user_id=current_user.id,
        client_id=None,
        entity_type="user",
        entity_id=user.id,
        action="CREATE_USER",
        summary=f"Created user {user.email} with role {user.role}",
        after_json={"email": user.email, "role": user.role, "client_ids": body.client_ids},
    )
    db.commit()
    db.refresh(user)
    return UserWithAccessOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        client_ids=body.client_ids,
    )


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: UserUpdate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    before = {"full_name": user.full_name, "role": user.role, "is_active": user.is_active}
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password:
        user.hashed_password = hash_password(body.password)

    log_audit(
        db,
        user_id=current_user.id,
        client_id=None,
        entity_type="user",
        entity_id=user.id,
        action="UPDATE_USER",
        summary=f"Updated user {user.email}",
        before_json=before,
        after_json={"full_name": user.full_name, "role": user.role, "is_active": user.is_active},
    )
    db.commit()
    db.refresh(user)
    return user


@router.put("/{user_id}/clients", response_model=UserWithAccessOut)
def assign_user_clients(
    user_id: int,
    assignments: List[ClientAccessAssign],
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    db.query(UserClientAccess).filter(UserClientAccess.user_id == user_id).delete()
    for a in assignments:
        db.add(
            UserClientAccess(
                user_id=user_id,
                client_id=a.client_id,
                can_edit=a.can_edit,
                can_review=a.can_review,
            )
        )
    log_audit(
        db,
        user_id=current_user.id,
        client_id=None,
        entity_type="user_client_access",
        entity_id=user_id,
        action="ASSIGN_CLIENTS",
        summary=f"Updated client assignments for {user.email}",
        after_json={"assignments": [a.model_dump() for a in assignments]},
    )
    db.commit()
    db.refresh(user)
    return UserWithAccessOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        client_ids=[a.client_id for a in assignments],
    )
