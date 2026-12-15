from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import assert_client_access, get_current_user
from app.core.database import get_db
from app.core.decimal_utils import ZERO, to_decimal
from app.models.client import Client, ClientGstin
from app.models.reconciliation import ExceptionItem, ReconciliationRun
from app.models.uploads import UploadedFile
from app.models.user import User, UserClientAccess

router = APIRouter(prefix="/dashboard", tags=["Dashboard & Analytics"])


@router.get("/summary")
def get_dashboard_summary(
    client_id: Optional[int] = None,
    gstin_id: Optional[int] = None,
    financial_year: Optional[str] = None,
    tax_period: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if client_id:
        assert_client_access(db, current_user, client_id)
        allowed_client_ids = [client_id]
    elif current_user.role == "admin":
        allowed_client_ids = [c.id for c in db.query(Client).filter(Client.is_active.is_(True)).all()]
    else:
        allowed_client_ids = [
            a.client_id
            for a in db.query(UserClientAccess).filter(UserClientAccess.user_id == current_user.id).all()
        ]

    if not allowed_client_ids:
        return {
            "clients_count": 0,
            "gstins_count": 0,
            "uploads_count": 0,
            "runs_count": 0,
            "matched_count": 0,
            "mismatched_count": 0,
            "missing_count": 0,
            "taxable_diff_total": "0.00",
            "tax_diff_total": "0.00",
            "unresolved_high_risk": 0,
            "period_trends": [],
            "recent_runs": [],
        }

    gstin_q = db.query(ClientGstin).filter(ClientGstin.client_id.in_(allowed_client_ids), ClientGstin.is_active.is_(True))
    upload_q = db.query(UploadedFile).filter(UploadedFile.client_id.in_(allowed_client_ids))
    run_q = db.query(ReconciliationRun).filter(ReconciliationRun.client_id.in_(allowed_client_ids))
    exc_q = db.query(ExceptionItem).filter(ExceptionItem.client_id.in_(allowed_client_ids))

    if gstin_id:
        gstin_q = gstin_q.filter(ClientGstin.id == gstin_id)
        upload_q = upload_q.filter(UploadedFile.gstin_id == gstin_id)
        run_q = run_q.filter(ReconciliationRun.gstin_id == gstin_id)
        exc_q = exc_q.filter(ExceptionItem.gstin_id == gstin_id)
    if financial_year:
        upload_q = upload_q.filter(UploadedFile.financial_year == financial_year)
        run_q = run_q.filter(ReconciliationRun.financial_year == financial_year)
    if tax_period:
        periods = [p.strip() for p in tax_period.split(",") if p.strip()]
        if len(periods) == 1:
            upload_q = upload_q.filter(UploadedFile.tax_period == periods[0])
            run_q = run_q.filter(ReconciliationRun.tax_period == periods[0])
            exc_q = exc_q.filter(ExceptionItem.tax_period == periods[0])
        elif periods:
            upload_q = upload_q.filter(UploadedFile.tax_period.in_(periods))
            run_q = run_q.filter(ReconciliationRun.tax_period.in_(periods))
            exc_q = exc_q.filter(ExceptionItem.tax_period.in_(periods))

    runs = run_q.order_by(ReconciliationRun.created_at.desc()).all()

    # Latest run per (gstin_id, tax_period, run_type) for clean non-duplicative KPI totals
    latest_by_scope = {}
    for r in runs:
        key = (r.gstin_id, r.tax_period)
        if key not in latest_by_scope:
            latest_by_scope[key] = r

    matched = mismatched = missing = 0
    taxable_diff = tax_diff = ZERO
    trends = []
    for (gid, tp), r in sorted(latest_by_scope.items(), key=lambda x: x[0][1]):
        m = r.summary_metrics_json or {}
        mc = int(m.get("matched_count", 0))
        mm = int(m.get("mismatched_count", 0))
        ms = int(m.get("missing_count", 0))
        txd = to_decimal(m.get("total_taxable_diff", 0))
        taxd = to_decimal(m.get("total_tax_diff", 0))
        matched += mc
        mismatched += mm
        missing += ms
        taxable_diff += txd
        tax_diff += taxd
        trends.append({
            "tax_period": tp,
            "gstin_id": gid,
            "matched": mc,
            "mismatched": mm,
            "missing": ms,
            "tax_diff": str(taxd),
        })

    unresolved_high = exc_q.filter(
        ExceptionItem.risk_level == "HIGH",
        ExceptionItem.status.in_(["OPEN", "IN_REVIEW", "REOPENED", "REJECTED"]),
    ).count()

    return {
        "clients_count": len(allowed_client_ids),
        "gstins_count": gstin_q.count(),
        "uploads_count": upload_q.count(),
        "runs_count": len(runs),
        "matched_count": matched,
        "mismatched_count": mismatched,
        "missing_count": missing,
        "taxable_diff_total": str(taxable_diff),
        "tax_diff_total": str(tax_diff),
        "unresolved_high_risk": unresolved_high,
        "period_trends": trends,
        "recent_runs": [
            {
                "id": r.id,
                "client_id": r.client_id,
                "gstin_id": r.gstin_id,
                "financial_year": r.financial_year,
                "tax_period": r.tax_period,
                "run_number": r.run_number,
                "run_type": r.run_type,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
                "summary": r.summary_metrics_json,
            }
            for r in runs[:10]
        ],
    }
