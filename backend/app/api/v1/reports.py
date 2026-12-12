import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import assert_client_access, get_current_user
from app.core.database import get_db
from app.models.reconciliation import ReconciliationRun
from app.models.user import User
from app.services.audit_service import log_audit
from app.services.report_generator import generate_excel_report, generate_pdf_report

router = APIRouter(prefix="/reports", tags=["Excel & PDF Reports"])


@router.get("/runs/{run_id}/excel")
def download_excel_report(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    assert_client_access(db, current_user, run.client_id)

    data = generate_excel_report(db, run)
    log_audit(
        db,
        user_id=current_user.id,
        client_id=run.client_id,
        entity_type="report",
        entity_id=run.id,
        action="EXPORT_EXCEL",
        summary=f"Exported Excel workbook for Run #{run.run_number}",
    )
    db.commit()

    fname = f"GST_Reconciliation_Run{run.run_number}_{run.tax_period}.xlsx"
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/runs/{run_id}/pdf")
def download_pdf_report(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    assert_client_access(db, current_user, run.client_id)

    data = generate_pdf_report(db, run)
    log_audit(
        db,
        user_id=current_user.id,
        client_id=run.client_id,
        entity_type="report",
        entity_id=run.id,
        action="EXPORT_PDF",
        summary=f"Exported PDF report for Run #{run.run_number}",
    )
    db.commit()

    fname = f"GST_Reconciliation_Report_Run{run.run_number}_{run.tax_period}.pdf"
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
