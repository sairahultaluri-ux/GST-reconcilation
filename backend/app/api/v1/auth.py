from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_token, decode_token, verify_password
from app.models.user import User
from app.schemas import LoginRequest, RefreshRequest, TokenResponse, UserOut
from app.services.audit_service import log_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled")

    access_token = create_token(str(user.id), user.role, token_type="access")
    refresh_token = create_token(str(user.id), user.role, token_type="refresh")
    log_audit(
        db,
        user_id=user.id,
        client_id=None,
        entity_type="user",
        entity_id=user.id,
        action="LOGIN",
        summary=f"User {user.email} signed in",
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token, user=UserOut.model_validate(user))


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(body: RefreshRequest, db: Session = Depends(get_db)):
    try:
        payload = decode_token(body.refresh_token)
        if payload.get("type") != "refresh":
            raise ValueError("Invalid token type")
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return TokenResponse(
        access_token=create_token(str(user.id), user.role, token_type="access"),
        refresh_token=create_token(str(user.id), user.role, token_type="refresh"),
        user=UserOut.model_validate(user),
    )


@router.post("/logout")
def logout(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_audit(
        db,
        user_id=current_user.id,
        client_id=None,
        entity_type="user",
        entity_id=current_user.id,
        action="LOGOUT",
        summary=f"User {current_user.email} logged out",
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user
