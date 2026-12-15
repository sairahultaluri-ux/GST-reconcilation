from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import assert_client_access, assert_gstin_access, get_current_user, require_roles
from app.core.database import get_db
from app.core.decimal_utils import quantize_amount, to_decimal
from app.models.reconciliation import (
    Gstr1Vs3bResult,
    Gstr2bVsPrMatch,
    Gstr9Working,
    ItcReconciliationItem,
    ReconciliationRun,
)
from app.models.user import User
from app.schemas import (
    BatchRunTriggerRequest,
    ItcReviewUpdate,
    ManualMatchRequest,
    ReconciliationRunOut,
    RunTriggerRequest,
)
from app.services.audit_service import log_audit
from app.services.recon_orchestrator import compare_runs, execute_reconciliation_run

router = APIRouter(prefix="/reconciliation", tags=["Reconciliation Engine"])


@router.post("/runs", response_model=ReconciliationRunOut)
def trigger_run(
    body: RunTriggerRequest,
    current_user: User = Depends(require_roles("admin", "preparer")),
    db: Session = Depends(get_db),
):
    gstin_obj = assert_gstin_access(db, current_user, body.gstin_id, require_edit=True)
    if gstin_obj.client_id != body.client_id:
        raise HTTPException(status_code=400, detail="GSTIN does not belong to client")

    tol_dict = body.tolerance_overrides.model_dump(exclude_none=True) if body.tolerance_overrides else None
    try:
        run = execute_reconciliation_run(
            db,
            client_id=body.client_id,
            gstin_id=body.gstin_id,
            tax_period=body.tax_period.strip(),
            financial_year=body.financial_year,
            run_type=body.run_type,
            user_id=current_user.id,
            tolerance_overrides=tol_dict,
            itc_params=body.itc_params,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.commit()
    db.refresh(run)
    return run


@router.post("/runs/batch")
def trigger_batch_runs(
    body: BatchRunTriggerRequest,
    current_user: User = Depends(require_roles("admin", "preparer")),
    db: Session = Depends(get_db),
):
    gstin_obj = assert_gstin_access(db, current_user, body.gstin_id, require_edit=True)
    if gstin_obj.client_id != body.client_id:
        raise HTTPException(status_code=400, detail="GSTIN does not belong to client")

    tol_dict = body.tolerance_overrides.model_dump(exclude_none=True) if body.tolerance_overrides else None
    periods = ["ANNUAL"] if body.run_type == "GSTR9" else list(dict.fromkeys(p.strip() for p in body.tax_periods if p.strip()))
    if not periods:
        raise HTTPException(status_code=400, detail="At least one tax period is required")

    created_runs: list[ReconciliationRun] = []
    skipped: list[dict] = []
    for p in periods:
        try:
            run = execute_reconciliation_run(
                db,
                client_id=body.client_id,
                gstin_id=body.gstin_id,
                tax_period=p,
                financial_year=body.financial_year,
                run_type=body.run_type,
                user_id=current_user.id,
                tolerance_overrides=tol_dict,
                itc_params=body.itc_params,
            )
            created_runs.append(run)
        except ValueError as exc:
            skipped.append({"tax_period": p, "reason": str(exc)})

    if not created_runs and skipped:
        raise HTTPException(status_code=400, detail=skipped[0]["reason"])

    db.commit()
    for r in created_runs:
        db.refresh(r)
    return {
        "runs": [ReconciliationRunOut.model_validate(r) for r in created_runs],
        "skipped": skipped,
    }


@router.get("/runs", response_model=list[ReconciliationRunOut])
def list_runs(
    client_id: int,
    gstin_id: Optional[int] = None,
    tax_period: Optional[str] = None,
    financial_year: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, client_id)
    q = db.query(ReconciliationRun).filter(ReconciliationRun.client_id == client_id)
    if gstin_id:
        q = q.filter(ReconciliationRun.gstin_id == gstin_id)
    if tax_period:
        periods = [p.strip() for p in tax_period.split(",") if p.strip()]
        if len(periods) == 1:
            q = q.filter(ReconciliationRun.tax_period == periods[0])
        elif periods:
            q = q.filter(ReconciliationRun.tax_period.in_(periods))
    if financial_year:
        q = q.filter(ReconciliationRun.financial_year == financial_year)
    return q.order_by(ReconciliationRun.created_at.desc(), ReconciliationRun.id.desc()).all()


@router.get("/runs/compare")
def compare_two_runs(
    run_a_id: int,
    run_b_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run_a = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_a_id).first()
    run_b = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_b_id).first()
    if not run_a or not run_b:
        raise HTTPException(status_code=404, detail="One or both runs not found")
    if run_a.client_id != run_b.client_id:
        raise HTTPException(status_code=400, detail="Cannot compare runs across different clients")
    assert_client_access(db, current_user, run_a.client_id)
    return compare_runs(db, run_a, run_b)


@router.post("/runs/{run_id}/sign-off", response_model=ReconciliationRunOut)
def sign_off_run(
    run_id: int,
    current_user: User = Depends(require_roles("reviewer", "admin")),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    assert_client_access(db, current_user, run.client_id, require_review=True)
    run.status = "SIGNED_OFF"
    run.signed_off_by = current_user.id
    run.signed_off_at = datetime.now(timezone.utc)
    log_audit(
        db,
        user_id=current_user.id,
        client_id=run.client_id,
        entity_type="reconciliation_run",
        entity_id=run.id,
        action="SIGN_OFF",
        summary=f"Run #{run.run_number} signed off by {current_user.email}",
    )
    db.commit()
    db.refresh(run)
    return run


@router.get("/runs/{run_id}/gstr1-vs-3b")
def get_gstr1_vs_3b(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    assert_client_access(db, current_user, run.client_id)
    rows = db.query(Gstr1Vs3bResult).filter(Gstr1Vs3bResult.run_id == run_id).order_by(Gstr1Vs3bResult.id).all()
    return {
        "run": ReconciliationRunOut.model_validate(run),
        "disclaimer": "GSTR-3B is a summary return. Comparisons are strictly at table-summary level.",
        "items": [
            {
                "id": r.id,
                "comparison_key": r.comparison_key,
                "category_label": r.category_label,
                "gstr1_tables": r.gstr1_tables,
                "gstr3b_table": r.gstr3b_table,
                "gstr1_taxable": str(r.gstr1_taxable),
                "gstr1_igst": str(r.gstr1_igst),
                "gstr1_cgst": str(r.gstr1_cgst),
                "gstr1_sgst": str(r.gstr1_sgst),
                "gstr1_cess": str(r.gstr1_cess),
                "gstr3b_taxable": str(r.gstr3b_taxable),
                "gstr3b_igst": str(r.gstr3b_igst),
                "gstr3b_cgst": str(r.gstr3b_cgst),
                "gstr3b_sgst": str(r.gstr3b_sgst),
                "gstr3b_cess": str(r.gstr3b_cess),
                "diff_taxable": str(r.diff_taxable),
                "diff_igst": str(r.diff_igst),
                "diff_cgst": str(r.diff_cgst),
                "diff_sgst": str(r.diff_sgst),
                "diff_cess": str(r.diff_cess),
                "pct_diff_taxable": str(r.pct_diff_taxable),
                "pct_diff_total_tax": str(r.pct_diff_total_tax),
                "amendment_impact_taxable": str(r.amendment_impact_taxable),
                "status": r.status,
                "explanation": r.explanation,
                "source_refs": r.source_refs_json,
            }
            for r in rows
        ],
    }


@router.get("/runs/{run_id}/gstr2b-vs-pr")
def get_gstr2b_vs_pr(
    run_id: int,
    match_status: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    assert_client_access(db, current_user, run.client_id)

    q = db.query(Gstr2bVsPrMatch).filter(Gstr2bVsPrMatch.run_id == run_id)
    if match_status and match_status != "ALL":
        q = q.filter(Gstr2bVsPrMatch.match_status == match_status)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Gstr2bVsPrMatch.supplier_gstin.ilike(like))
            | (Gstr2bVsPrMatch.supplier_name.ilike(like))
            | (Gstr2bVsPrMatch.invoice_number_2b.ilike(like))
            | (Gstr2bVsPrMatch.invoice_number_pr.ilike(like))
        )
    total = q.count()
    rows = q.order_by(Gstr2bVsPrMatch.id).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": m.id,
                "match_status": m.match_status,
                "match_score": str(m.match_score),
                "match_rule": m.match_rule,
                "supplier_gstin": m.supplier_gstin,
                "supplier_name": m.supplier_name,
                "doc_type": m.doc_type,
                "invoice_number_2b": m.invoice_number_2b,
                "invoice_number_pr": m.invoice_number_pr,
                "invoice_date_2b": m.invoice_date_2b.isoformat() if m.invoice_date_2b else None,
                "invoice_date_pr": m.invoice_date_pr.isoformat() if m.invoice_date_pr else None,
                "taxable_2b": str(m.taxable_2b),
                "taxable_pr": str(m.taxable_pr),
                "igst_2b": str(m.igst_2b),
                "igst_pr": str(m.igst_pr),
                "cgst_2b": str(m.cgst_2b),
                "cgst_pr": str(m.cgst_pr),
                "sgst_2b": str(m.sgst_2b),
                "sgst_pr": str(m.sgst_pr),
                "cess_2b": str(m.cess_2b),
                "cess_pr": str(m.cess_pr),
                "diff_taxable": str(m.diff_taxable),
                "diff_igst": str(m.diff_igst),
                "diff_cgst": str(m.diff_cgst),
                "diff_sgst": str(m.diff_sgst),
                "diff_cess": str(m.diff_cess),
                "source_refs": m.source_refs_json,
                "reviewer_note": m.reviewer_note,
            }
            for m in rows
        ],
    }


@router.post("/2b-vs-pr/manual-match")
def manual_match_2b_pr(
    body: ManualMatchRequest,
    current_user: User = Depends(require_roles("admin", "preparer", "reviewer")),
    db: Session = Depends(get_db),
):
    m2b = db.query(Gstr2bVsPrMatch).filter(Gstr2bVsPrMatch.id == body.match_id_2b_only).first()
    mpr = db.query(Gstr2bVsPrMatch).filter(Gstr2bVsPrMatch.id == body.match_id_pr_only).first()
    if not m2b or not mpr:
        raise HTTPException(status_code=404, detail="Match record(s) not found")
    if m2b.run_id != mpr.run_id:
        raise HTTPException(status_code=400, detail="Records belong to different reconciliation runs")
    assert_client_access(db, current_user, m2b.client_id, require_edit=True)

    if m2b.match_status != "MISSING_IN_BOOKS" or mpr.match_status != "MISSING_IN_2B":
        raise HTTPException(status_code=400, detail="Manual match requires one MISSING_IN_BOOKS and one MISSING_IN_2B record")

    m2b.pr_record_id = mpr.pr_record_id
    m2b.invoice_number_pr = mpr.invoice_number_pr
    m2b.invoice_date_pr = mpr.invoice_date_pr
    m2b.taxable_pr = mpr.taxable_pr
    m2b.igst_pr = mpr.igst_pr
    m2b.cgst_pr = mpr.cgst_pr
    m2b.sgst_pr = mpr.sgst_pr
    m2b.cess_pr = mpr.cess_pr
    m2b.diff_taxable = quantize_amount(to_decimal(m2b.taxable_2b) - to_decimal(m2b.taxable_pr))
    m2b.diff_igst = quantize_amount(to_decimal(m2b.igst_2b) - to_decimal(m2b.igst_pr))
    m2b.diff_cgst = quantize_amount(to_decimal(m2b.cgst_2b) - to_decimal(m2b.cgst_pr))
    m2b.diff_sgst = quantize_amount(to_decimal(m2b.sgst_2b) - to_decimal(m2b.sgst_pr))
    m2b.diff_cess = quantize_amount(to_decimal(m2b.cess_2b) - to_decimal(m2b.cess_pr))
    m2b.match_status = "MANUAL_MATCHED"
    m2b.match_score = Decimal("100.00")
    m2b.match_rule = f"Manually matched by {current_user.email}"
    m2b.reviewer_note = body.reviewer_note
    m2b.source_refs_json = {
        **(m2b.source_refs_json or {}),
        "purchase_register": (mpr.source_refs_json or {}).get("purchase_register"),
    }

    db.delete(mpr)
    log_audit(
        db,
        user_id=current_user.id,
        client_id=m2b.client_id,
        entity_type="gstr2b_vs_pr_match",
        entity_id=m2b.id,
        action="MANUAL_MATCH",
        summary=f"Manually matched 2B '{m2b.invoice_number_2b}' with PR '{m2b.invoice_number_pr}'",
    )
    db.commit()
    return {"message": "Manual match completed", "match_id": m2b.id}


@router.get("/runs/{run_id}/itc")
def get_itc_reconciliation(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    assert_client_access(db, current_user, run.client_id)
    rows = db.query(ItcReconciliationItem).filter(ItcReconciliationItem.run_id == run_id).order_by(ItcReconciliationItem.id).all()
    return {
        "disclaimer": "ITC legal eligibility (Sec 16, Sec 17(5), Rules 37/42/43) is flagged for human CA review and is never auto-determined solely from invoice presence.",
        "items": [
            {
                "id": it.id,
                "particulars": it.particulars,
                "classification": it.classification,
                "itc_2b_igst": str(it.itc_2b_igst),
                "itc_2b_cgst": str(it.itc_2b_cgst),
                "itc_2b_sgst": str(it.itc_2b_sgst),
                "itc_2b_cess": str(it.itc_2b_cess),
                "itc_books_igst": str(it.itc_books_igst),
                "itc_books_cgst": str(it.itc_books_cgst),
                "itc_books_sgst": str(it.itc_books_sgst),
                "itc_books_cess": str(it.itc_books_cess),
                "itc_3b_igst": str(it.itc_3b_igst),
                "itc_3b_cgst": str(it.itc_3b_cgst),
                "itc_3b_sgst": str(it.itc_3b_sgst),
                "itc_3b_cess": str(it.itc_3b_cess),
                "variance_igst": str(it.variance_igst),
                "variance_cgst": str(it.variance_cgst),
                "variance_sgst": str(it.variance_sgst),
                "variance_cess": str(it.variance_cess),
                "rule_reference": it.rule_reference,
                "calculation": it.calculation_json,
                "human_review_required": it.human_review_required,
                "review_status": it.review_status,
            }
            for it in rows
        ],
    }


@router.patch("/itc/{item_id}")
def update_itc_review(
    item_id: int,
    body: ItcReviewUpdate,
    current_user: User = Depends(require_roles("reviewer", "admin", "preparer")),
    db: Session = Depends(get_db),
):
    it = db.query(ItcReconciliationItem).filter(ItcReconciliationItem.id == item_id).first()
    if not it:
        raise HTTPException(status_code=404, detail="ITC item not found")
    assert_client_access(db, current_user, it.client_id, require_edit=True)
    if body.review_status == "APPROVED" and current_user.role not in ("reviewer", "admin"):
        raise HTTPException(status_code=403, detail="Only Reviewer or Admin can approve ITC classification")

    it.review_status = body.review_status
    if body.classification:
        it.classification = body.classification
    log_audit(
        db,
        user_id=current_user.id,
        client_id=it.client_id,
        entity_type="itc_item",
        entity_id=it.id,
        action="ITC_REVIEW_UPDATE",
        summary=f"ITC item #{it.id} updated to {it.review_status}",
    )
    db.commit()
    return {"id": it.id, "review_status": it.review_status, "classification": it.classification}


@router.get("/runs/{run_id}/gstr9")
def get_gstr9_workings(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    assert_client_access(db, current_user, run.client_id)
    rows = db.query(Gstr9Working).filter(Gstr9Working.run_id == run_id).order_by(Gstr9Working.id).all()
    return {
        "disclaimer": "GSTR-9 Annual Reconciliation Working Aid only. Does NOT file annual returns or certify correctness.",
        "financial_year": run.financial_year,
        "items": [
            {
                "id": g.id,
                "gstr9_table": g.gstr9_table,
                "description": g.description,
                "section_group": g.section_group,
                "taxable_value": str(g.taxable_value),
                "igst": str(g.igst),
                "cgst": str(g.cgst),
                "sgst": str(g.sgst),
                "cess": str(g.cess),
                "books_value": str(g.books_value),
                "variance": str(g.variance),
                "formula_explanation": g.formula_explanation,
                "source_breakdown": g.source_breakdown_json,
            }
            for g in rows
        ],
    }
