from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import assert_client_access, assert_gstin_access, get_current_user, require_roles
from app.core.database import get_db
from app.models.uploads import UploadedFile
from app.models.user import User
from app.schemas import UploadedFileOut
from app.services.audit_service import log_audit
from app.services.file_parser import process_upload

router = APIRouter(prefix="/uploads", tags=["Upload Centre"])


@router.get("", response_model=List[UploadedFileOut])
def list_uploads(
    client_id: int,
    gstin_id: Optional[int] = None,
    tax_period: Optional[str] = None,
    return_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, client_id)
    q = db.query(UploadedFile).filter(UploadedFile.client_id == client_id)
    if gstin_id:
        q = q.filter(UploadedFile.gstin_id == gstin_id)
    if tax_period:
        periods = [p.strip() for p in tax_period.split(",") if p.strip()]
        if len(periods) == 1:
            q = q.filter(UploadedFile.tax_period == periods[0])
        elif periods:
            q = q.filter(UploadedFile.tax_period.in_(periods))
    if return_type:
        q = q.filter(UploadedFile.return_type == return_type)
    return q.order_by(UploadedFile.created_at.desc(), UploadedFile.id.desc()).all()


@router.post("", response_model=List[UploadedFileOut])
async def upload_gst_file(
    client_id: int = Form(...),
    gstin_id: int = Form(...),
    return_type: str = Form(...),  # GSTR1 | GSTR3B | GSTR2B | PURCHASE_REGISTER
    tax_period: str = Form(...),   # MMYYYY (or primary month when tax_periods is set)
    tax_periods: Optional[str] = Form(None),  # optional comma-separated MMYYYY list
    mapping_profile_id: Optional[int] = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("admin", "preparer")),
    db: Session = Depends(get_db),
):
    if return_type not in ("GSTR1", "GSTR3B", "GSTR2B", "PURCHASE_REGISTER"):
        raise HTTPException(status_code=400, detail="Unsupported return_type")

    gstin_obj = assert_gstin_access(db, current_user, gstin_id, require_edit=True)
    if gstin_obj.client_id != client_id:
        raise HTTPException(status_code=400, detail="GSTIN does not belong to specified client")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    raw_periods = tax_periods if tax_periods and tax_periods.strip() else tax_period
    parsed_periods = [p.strip() for p in raw_periods.split(",") if p.strip()]

    try:
        created = process_upload(
            db,
            client_gstin=gstin_obj,
            return_type=return_type,
            tax_period=parsed_periods[0] if parsed_periods else tax_period.strip(),
            original_filename=file.filename or "upload",
            content=content,
            uploaded_by=current_user.id,
            mapping_profile_id=mapping_profile_id,
            target_periods=parsed_periods or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    for uf in created:
        log_audit(
            db,
            user_id=current_user.id,
            client_id=client_id,
            entity_type="uploaded_file",
            entity_id=uf.id,
            action=f"UPLOAD_{uf.status}",
            summary=f"Uploaded {uf.original_filename} ({uf.return_type} {uf.tax_period}) -> {uf.status} ({uf.row_count} rows)",
            after_json={"sha256": uf.sha256_hash, "status": uf.status, "errors": uf.validation_errors_json},
        )
    db.commit()
    return created


@router.get("/{file_id}/download")
def download_original_file(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uf = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
    if not uf:
        raise HTTPException(status_code=404, detail="Uploaded file not found")
    assert_client_access(db, current_user, uf.client_id)

    p = Path(uf.stored_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Stored file not found on disk")
    return FileResponse(path=str(p), filename=uf.original_filename)
