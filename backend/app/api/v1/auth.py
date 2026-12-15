from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.models.client import Client, ClientGstin
from app.models.user import User, UserClientAccess
from app.schemas import LoginRequest, RefreshRequest, RegisterRequest, TokenResponse, UserOut
from app.services.audit_service import log_audit
from app.services.gst_validator import extract_pan_from_gstin, validate_gstin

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


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email_clean = body.email.strip().lower()
    if db.query(User).filter(User.email == email_clean).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An account with this email already exists")

    gstin_clean = body.gstin.strip().upper() if body.gstin and body.gstin.strip() else None
    legal_clean = body.legal_name.strip() if body.legal_name and body.legal_name.strip() else None

    state_code = state_name = None
    if gstin_clean:
        ok, err, state_code, state_name = validate_gstin(gstin_clean, verify_checksum=True)
        if not ok or not state_code or not state_name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err or "Invalid GSTIN")
        if db.query(ClientGstin).filter(ClientGstin.gstin == gstin_clean).first():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"GSTIN '{gstin_clean}' is already registered",
            )

    user = User(
        email=email_clean,
        full_name=body.full_name.strip(),
        hashed_password=hash_password(body.password),
        role="preparer",
        is_active=True,
    )
    db.add(user)
    db.flush()

    created_client_id = None
    if gstin_clean or legal_clean:
        client = Client(
            legal_name=legal_clean or f"Workspace ({gstin_clean})",
            pan=extract_pan_from_gstin(gstin_clean) if gstin_clean else None,
            default_fy=body.default_fy or "2025-26",
            is_demo=False,
            created_by=user.id,
        )
        db.add(client)
        db.flush()
        created_client_id = client.id

        db.add(
            UserClientAccess(
                user_id=user.id,
                client_id=client.id,
                can_edit=True,
                can_review=False,
            )
        )

        if gstin_clean and state_code and state_name:
            db.add(
                ClientGstin(
                    client_id=client.id,
                    gstin=gstin_clean,
                    state_code=state_code,
                    state_name=state_name,
                    registration_type="Regular",
                    filing_frequency="Monthly",
                    is_primary=True,
                )
            )

    log_audit(
        db,
        user_id=user.id,
        client_id=created_client_id,
        entity_type="user",
        entity_id=user.id,
        action="REGISTER",
        summary=f"Self-registered user {user.email}" + (f" with GSTIN {gstin_clean}" if gstin_clean else ""),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(user)

    return TokenResponse(
        access_token=create_token(str(user.id), user.role, token_type="access"),
        refresh_token=create_token(str(user.id), user.role, token_type="refresh"),
        user=UserOut.model_validate(user),
    )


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
