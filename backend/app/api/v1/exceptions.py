from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import assert_client_access, get_current_user, require_roles
from app.core.database import get_db
from app.models.reconciliation import ExceptionItem
from app.models.user import User
from app.schemas import ExceptionOut, ExceptionUpdateRequest
from app.services.exception_service import transition_exception

router = APIRouter(prefix="/exceptions", tags=["Exception Management"])


@router.get("")
def list_exceptions(
    client_id: int,
    gstin_id: Optional[int] = None,
    run_id: Optional[int] = None,
    module: Optional[str] = None,
    category: Optional[str] = None,
    risk_level: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, client_id)
    q = db.query(ExceptionItem).filter(ExceptionItem.client_id == client_id)
    if gstin_id:
        q = q.filter(ExceptionItem.gstin_id == gstin_id)
    if run_id:
        q = q.filter(ExceptionItem.run_id == run_id)
    if module and module != "ALL":
        q = q.filter(ExceptionItem.module == module)
    if category and category != "ALL":
        q = q.filter(ExceptionItem.category == category)
    if risk_level and risk_level != "ALL":
        q = q.filter(ExceptionItem.risk_level == risk_level)
    if status and status != "ALL":
        q = q.filter(ExceptionItem.status == status)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((ExceptionItem.title.ilike(like)) | (ExceptionItem.reason.ilike(like)))

    total = q.count()
    items = q.order_by(ExceptionItem.created_at.desc(), ExceptionItem.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [ExceptionOut.model_validate(e) for e in items],
    }


@router.get("/{exception_id}", response_model=ExceptionOut)
def get_exception(
    exception_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exc = db.query(ExceptionItem).filter(ExceptionItem.id == exception_id).first()
    if not exc:
        raise HTTPException(status_code=404, detail="Exception not found")
    assert_client_access(db, current_user, exc.client_id)
    return exc


@router.patch("/{exception_id}", response_model=ExceptionOut)
def update_exception_status(
    exception_id: int,
    body: ExceptionUpdateRequest,
    current_user: User = Depends(require_roles("admin", "preparer", "reviewer")),
    db: Session = Depends(get_db),
):
    exc = db.query(ExceptionItem).filter(ExceptionItem.id == exception_id).first()
    if not exc:
        raise HTTPException(status_code=404, detail="Exception not found")
    assert_client_access(db, current_user, exc.client_id, require_edit=True)

    try:
        transition_exception(
            db,
            exception=exc,
            actor_id=current_user.id,
            actor_role=current_user.role,
            new_status=body.status,
            comment=body.comment,
            assigned_to_id=body.assigned_to_id,
        )
    except PermissionError as perr:
        raise HTTPException(status_code=403, detail=str(perr))
    except ValueError as verr:
        raise HTTPException(status_code=400, detail=str(verr))

    db.commit()
    db.refresh(exc)
    return exc
