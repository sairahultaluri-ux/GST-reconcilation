from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import assert_client_access, get_current_user, require_roles
from app.core.database import get_db
from app.models.client import Client, ClientGstin
from app.models.user import User, UserClientAccess
from app.schemas import ClientCreate, ClientGstinCreate, ClientGstinOut, ClientOut, ClientUpdate
from app.services.audit_service import log_audit
from app.services.gst_validator import extract_pan_from_gstin, validate_gstin

router = APIRouter(prefix="/clients", tags=["Clients & GSTIN Master"])


@router.get("", response_model=List[ClientOut])
def list_clients(
    include_demo: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Client).filter(Client.is_active.is_(True))
    if not include_demo:
        q = q.filter(Client.is_demo.is_(False))
    if current_user.role != "admin":
        assigned_ids = [
            a.client_id
            for a in db.query(UserClientAccess).filter(UserClientAccess.user_id == current_user.id).all()
        ]
        if not assigned_ids:
            return []
        q = q.filter(Client.id.in_(assigned_ids))
    return q.order_by(Client.is_demo.asc(), Client.legal_name.asc()).all()


@router.post("", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(
    body: ClientCreate,
    current_user: User = Depends(require_roles("admin", "preparer")),
    db: Session = Depends(get_db),
):
    client = Client(
        legal_name=body.legal_name.strip(),
        trade_name=body.trade_name.strip() if body.trade_name else None,
        pan=body.pan.strip().upper() if body.pan else None,
        default_fy=body.default_fy,
        notes=body.notes,
        is_demo=body.is_demo,
        created_by=current_user.id,
    )
    db.add(client)
    db.flush()

    if current_user.role != "admin":
        db.add(
            UserClientAccess(
                user_id=current_user.id,
                client_id=client.id,
                can_edit=True,
                can_review=False,
            )
        )

    log_audit(
        db,
        user_id=current_user.id,
        client_id=client.id,
        entity_type="client",
        entity_id=client.id,
        action="CREATE_CLIENT",
        summary=f"Created client '{client.legal_name}'",
        after_json={"legal_name": client.legal_name, "default_fy": client.default_fy},
    )
    db.commit()
    db.refresh(client)
    return client


@router.get("/{client_id}", response_model=ClientOut)
def get_client(
    client_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return assert_client_access(db, current_user, client_id)


@router.patch("/{client_id}", response_model=ClientOut)
def update_client(
    client_id: int,
    body: ClientUpdate,
    current_user: User = Depends(require_roles("admin", "preparer")),
    db: Session = Depends(get_db),
):
    client = assert_client_access(db, current_user, client_id, require_edit=True)
    before = {"legal_name": client.legal_name, "default_fy": client.default_fy, "pan": client.pan}
    for field in ("legal_name", "trade_name", "pan", "default_fy", "notes", "is_active"):
        val = getattr(body, field)
        if val is not None:
            setattr(client, field, val.upper() if field == "pan" and isinstance(val, str) else val)

    log_audit(
        db,
        user_id=current_user.id,
        client_id=client.id,
        entity_type="client",
        entity_id=client.id,
        action="UPDATE_CLIENT",
        summary=f"Updated client '{client.legal_name}'",
        before_json=before,
        after_json={"legal_name": client.legal_name, "default_fy": client.default_fy, "pan": client.pan},
    )
    db.commit()
    db.refresh(client)
    return client


@router.get("/{client_id}/gstins", response_model=List[ClientGstinOut])
def list_client_gstins(
    client_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, client_id)
    return db.query(ClientGstin).filter(ClientGstin.client_id == client_id, ClientGstin.is_active.is_(True)).all()


@router.post("/{client_id}/gstins", response_model=ClientGstinOut, status_code=status.HTTP_201_CREATED)
def add_client_gstin(
    client_id: int,
    body: ClientGstinCreate,
    current_user: User = Depends(require_roles("admin", "preparer")),
    db: Session = Depends(get_db),
):
    client = assert_client_access(db, current_user, client_id, require_edit=True)
    gstin_clean = body.gstin.strip().upper()
    ok, err, state_code, state_name = validate_gstin(gstin_clean, verify_checksum=body.verify_checksum)
    if not ok or not state_code or not state_name:
        raise HTTPException(status_code=400, detail=err)

    if db.query(ClientGstin).filter(ClientGstin.gstin == gstin_clean).first():
        raise HTTPException(status_code=400, detail=f"GSTIN '{gstin_clean}' is already registered")

    if not client.pan:
        client.pan = extract_pan_from_gstin(gstin_clean)

    rec = ClientGstin(
        client_id=client_id,
        gstin=gstin_clean,
        state_code=state_code,
        state_name=state_name,
        registration_type=body.registration_type,
        filing_frequency=body.filing_frequency,
        is_primary=body.is_primary,
    )
    db.add(rec)
    db.flush()

    log_audit(
        db,
        user_id=current_user.id,
        client_id=client_id,
        entity_type="client_gstin",
        entity_id=rec.id,
        action="ADD_GSTIN",
        summary=f"Added GSTIN {gstin_clean} ({state_name}) to client '{client.legal_name}'",
        after_json={"gstin": gstin_clean, "state": state_name},
    )
    db.commit()
    db.refresh(rec)
    return rec
