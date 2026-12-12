from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import assert_client_access, client_ip, get_current_user, require_roles
from app.core.database import get_db
from app.models.client import ClientGSTIN
from app.models.reconciliation import (
    GSTR9Working,
    ITCRuleComputation,
    ITCWorking,
    Recon1vs3BResult,
    Recon2BvsPRMatch,
    ReconciliationRun,
)
from app.models.user import User, UserRole
from app.schemas.recon import (
    GSTR9WorkingOut,
    ITCClassifyRequest,
    ITCRuleComputationOut,
    ITCRuleComputeRequest,
    ITCWorkingOut,
    ManualMatchRequest,
    Recon1vs3BResultOut,
    Recon2BvsPRMatchOut,
    ReconRunOut,
    RunReconRequest,
)
from app.services.audit_service import record_audit_log
from app.services.gstr9_service import run_gstr9_reconciliation
from app.services.itc_service import compute_itc_rule_working, run_itc_reconciliation
from app.services.recon_1_vs_3b import run_gstr1_vs_3b
from app.services.recon_2b_vs_pr import apply_manual_match, run_gstr2b_vs_pr

router = APIRouter(prefix="/reconciliations", tags=["Reconciliation Engines"])


def _verify_client_gstin(db: Session, client_id: int, gstin_id: int) -> ClientGSTIN:
    g = db.query(ClientGSTIN).filter(ClientGSTIN.id == gstin_id, ClientGSTIN.client_id == client_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="GSTIN does not belong to client")
    return g


@router.get("/runs", response_model=List[ReconRunOut])
def list_runs(
    client_id: int,
    gstin_id: Optional[int] = None,
    recon_type: Optional[str] = None,
    financial_year: Optional[str] = None,
    tax_period: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, client_id)
    q = db.query(ReconciliationRun).filter(ReconciliationRun.client_id == client_id)
    if gstin_id:
        q = q.filter(ReconciliationRun.gstin_id == gstin_id)
    if recon_type:
        q = q.filter(ReconciliationRun.recon_type == recon_type.upper())
    if financial_year:
        q = q.filter(ReconciliationRun.financial_year == financial_year)
    if tax_period:
        q = q.filter(ReconciliationRun.tax_period == tax_period)
    return q.order_by(ReconciliationRun.id.desc()).all()


@router.get("/runs/compare")
def compare_runs(
    run_a_id: int,
    run_b_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run_a = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_a_id).first()
    run_b = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_b_id).first()
    if not run_a or not run_b:
        raise HTTPException(status_code=404, detail="One or both reconciliation runs not found")
    assert_client_access(db, current_user, run_a.client_id)
    assert_client_access(db, current_user, run_b.client_id)
    if run_a.client_id != run_b.client_id or run_a.recon_type != run_b.recon_type:
        raise HTTPException(status_code=422, detail="Runs must belong to the same client and reconciliation type")

    changed_sources = []
    keys = set((run_a.source_file_manifest or {}).keys()) | set((run_b.source_file_manifest or {}).keys())
    for k in sorted(keys):
        fa = (run_a.source_file_manifest or {}).get(k)
        fb = (run_b.source_file_manifest or {}).get(k)
        ha = fa.get("sha256") if isinstance(fa, dict) else fa
        hb = fb.get("sha256") if isinstance(fb, dict) else fb
        if ha != hb:
            changed_sources.append({"source": k, "run_a": fa, "run_b": fb})

    return {
        "run_a": ReconRunOut.model_validate(run_a),
        "run_b": ReconRunOut.model_validate(run_b),
        "changed_sources": changed_sources,
        "summary_a": run_a.summary_metrics,
        "summary_b": run_b.summary_metrics,
    }


@router.post("/gstr1-vs-3b", response_model=ReconRunOut)
def trigger_1_vs_3b(
    payload: RunReconRequest,
    request: Request,
    current_user: User = Depends(require_roles([UserRole.ADMIN, UserRole.PREPARER])),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, payload.client_id)
    _verify_client_gstin(db, payload.client_id, payload.gstin_id)
    try:
        run = run_gstr1_vs_3b(
            db,
            client_id=payload.client_id,
            gstin_id=payload.gstin_id,
            financial_year=payload.financial_year,
            tax_period=payload.tax_period,
            executed_by_id=current_user.id,
            rule_set_version=payload.rule_set_version,
            amount_tolerance=payload.amount_tolerance,
            percentage_tolerance=payload.percentage_tolerance,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="RECON_GSTR1_VS_3B",
        entity_type="ReconciliationRun",
        entity_id=str(run.id),
        user_id=current_user.id,
        client_id=payload.client_id,
        details={"run_number": run.run_number, "period": payload.tax_period},
        ip_address=client_ip(request),
    )
    db.commit()
    return run


@router.get("/gstr1-vs-3b/{run_id}", response_model=List[Recon1vs3BResultOut])
def get_1_vs_3b_results(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    assert_client_access(db, current_user, run.client_id)
    return db.query(Recon1vs3BResult).filter(Recon1vs3BResult.run_id == run_id).order_by(Recon1vs3BResult.id.asc()).all()


@router.post("/gstr2b-vs-pr", response_model=ReconRunOut)
def trigger_2b_vs_pr(
    payload: RunReconRequest,
    request: Request,
    current_user: User = Depends(require_roles([UserRole.ADMIN, UserRole.PREPARER])),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, payload.client_id)
    _verify_client_gstin(db, payload.client_id, payload.gstin_id)
    try:
        run = run_gstr2b_vs_pr(
            db,
            client_id=payload.client_id,
            gstin_id=payload.gstin_id,
            financial_year=payload.financial_year,
            tax_period=payload.tax_period,
            executed_by_id=current_user.id,
            rule_set_version=payload.rule_set_version,
            amount_tolerance=payload.amount_tolerance,
            percentage_tolerance=payload.percentage_tolerance,
            date_tolerance_days=payload.date_tolerance_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="RECON_GSTR2B_VS_PR",
        entity_type="ReconciliationRun",
        entity_id=str(run.id),
        user_id=current_user.id,
        client_id=payload.client_id,
        details={"run_number": run.run_number, "period": payload.tax_period},
        ip_address=client_ip(request),
    )
    db.commit()
    return run


@router.get("/gstr2b-vs-pr/{run_id}", response_model=List[Recon2BvsPRMatchOut])
def get_2b_vs_pr_matches(
    run_id: int,
    match_category: Optional[str] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    assert_client_access(db, current_user, run.client_id)
    q = db.query(Recon2BvsPRMatch).filter(Recon2BvsPRMatch.run_id == run_id)
    if match_category:
        q = q.filter(Recon2BvsPRMatch.match_category == match_category.upper())
    rows = q.order_by(Recon2BvsPRMatch.id.asc()).all()
    if search:
        s = search.strip().lower()
        rows = [
            r
            for r in rows
            if s in (r.supplier_gstin or "").lower()
            or s in (r.supplier_name or "").lower()
            or s in (r.invoice_number_2b or "").lower()
            or s in (r.invoice_number_pr or "").lower()
        ]
    return rows


@router.post("/gstr2b-vs-pr/manual-match", response_model=Recon2BvsPRMatchOut)
def manual_match_records(
    payload: ManualMatchRequest,
    current_user: User = Depends(require_roles([UserRole.ADMIN, UserRole.PREPARER, UserRole.REVIEWER])),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == payload.run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    assert_client_access(db, current_user, run.client_id)
    try:
        return apply_manual_match(
            db,
            run=run,
            gstr2b_record_id=payload.gstr2b_record_id,
            pr_record_id=payload.pr_record_id,
            reason=payload.reason,
            actor_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/itc", response_model=ReconRunOut)
def trigger_itc(
    payload: RunReconRequest,
    request: Request,
    current_user: User = Depends(require_roles([UserRole.ADMIN, UserRole.PREPARER])),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, payload.client_id)
    _verify_client_gstin(db, payload.client_id, payload.gstin_id)
    try:
        run = run_itc_reconciliation(
            db,
            client_id=payload.client_id,
            gstin_id=payload.gstin_id,
            financial_year=payload.financial_year,
            tax_period=payload.tax_period,
            executed_by_id=current_user.id,
            rule_set_version=payload.rule_set_version,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record_audit_log(
        db,
        action="RECON_ITC",
        entity_type="ReconciliationRun",
        entity_id=str(run.id),
        user_id=current_user.id,
        client_id=payload.client_id,
        details={"run_number": run.run_number, "period": payload.tax_period},
        ip_address=client_ip(request),
    )
    db.commit()
    return run


@router.get("/itc/{run_id}", response_model=List[ITCWorkingOut])
def get_itc_workings(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    assert_client_access(db, current_user, run.client_id)
    return db.query(ITCWorking).filter(ITCWorking.run_id == run_id).order_by(ITCWorking.id.asc()).all()


@router.patch("/itc/items/{working_id}", response_model=ITCWorkingOut)
def classify_itc_item(
    working_id: int,
    payload: ITCClassifyRequest,
    current_user: User = Depends(require_roles([UserRole.ADMIN, UserRole.PREPARER, UserRole.REVIEWER])),
    db: Session = Depends(get_db),
):
    item = db.query(ITCWorking).filter(ITCWorking.id == working_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="ITC working item not found")
    assert_client_access(db, current_user, item.client_id)
    if payload.review_status == "APPROVED" and current_user.role not in (UserRole.ADMIN.value, UserRole.REVIEWER.value):
        raise HTTPException(status_code=403, detail="Only Reviewer or Admin can approve ITC classification")

    item.classification = payload.classification
    if payload.rule_reference is not None:
        item.rule_reference = payload.rule_reference
    item.review_status = payload.review_status
    item.reviewer_notes = payload.reviewer_notes
    item.reviewed_by_id = current_user.id
    if payload.itc_reversed_amount is not None:
        item.itc_reversed_amount = payload.itc_reversed_amount
    if payload.itc_reclaimed_amount is not None:
        item.itc_reclaimed_amount = payload.itc_reclaimed_amount

    record_audit_log(
        db,
        action="ITC_CLASSIFIED",
        entity_type="ITCWorking",
        entity_id=str(item.id),
        user_id=current_user.id,
        client_id=item.client_id,
        details={"classification": item.classification, "review_status": item.review_status},
    )
    db.commit()
    db.refresh(item)
    return item


@router.post("/itc/rules/compute", response_model=ITCRuleComputationOut)
def compute_itc_rule(
    payload: ITCRuleComputeRequest,
    current_user: User = Depends(require_roles([UserRole.ADMIN, UserRole.PREPARER, UserRole.REVIEWER])),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, payload.client_id)
    _verify_client_gstin(db, payload.client_id, payload.gstin_id)
    return compute_itc_rule_working(
        db,
        client_id=payload.client_id,
        gstin_id=payload.gstin_id,
        financial_year=payload.financial_year,
        tax_period=payload.tax_period,
        run_id=payload.run_id,
        rule_code=payload.rule_code,
        inputs=payload.inputs,
        notes=payload.notes,
        actor_id=current_user.id,
    )


@router.get("/itc/rules/list", response_model=List[ITCRuleComputationOut])
def list_itc_rule_computations(
    client_id: int,
    gstin_id: int,
    financial_year: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, client_id)
    return (
        db.query(ITCRuleComputation)
        .filter(
            ITCRuleComputation.client_id == client_id,
            ITCRuleComputation.gstin_id == gstin_id,
            ITCRuleComputation.financial_year == financial_year,
        )
        .order_by(ITCRuleComputation.id.desc())
        .all()
    )


@router.post("/gstr9", response_model=ReconRunOut)
def trigger_gstr9(
    payload: RunReconRequest,
    request: Request,
    current_user: User = Depends(require_roles([UserRole.ADMIN, UserRole.PREPARER])),
    db: Session = Depends(get_db),
):
    assert_client_access(db, current_user, payload.client_id)
    _verify_client_gstin(db, payload.client_id, payload.gstin_id)
    try:
        run = run_gstr9_reconciliation(
            db,
            client_id=payload.client_id,
            gstin_id=payload.gstin_id,
            financial_year=payload.financial_year,
            executed_by_id=current_user.id,
            rule_set_version=payload.rule_set_version,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record_audit_log(
        db,
        action="RECON_GSTR9",
        entity_type="ReconciliationRun",
        entity_id=str(run.id),
        user_id=current_user.id,
        client_id=payload.client_id,
        details={"run_number": run.run_number, "financial_year": payload.financial_year},
        ip_address=client_ip(request),
    )
    db.commit()
    return run


@router.get("/gstr9/{run_id}", response_model=List[GSTR9WorkingOut])
def get_gstr9_workings(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    assert_client_access(db, current_user, run.client_id)
    return db.query(GSTR9Working).filter(GSTR9Working.run_id == run_id).order_by(GSTR9Working.id.asc()).all()
