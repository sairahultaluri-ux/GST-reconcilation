from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.decimal_utils import ZERO, to_decimal
from app.models.reconciliation import (
    Gstr1Vs3bResult,
    Gstr2bVsPrMatch,
    Gstr9Working,
    ItcReconciliationItem,
    ReconciliationRun,
)
from app.models.uploads import UploadedFile
from app.services.audit_service import log_audit
from app.services.exception_service import generate_exceptions_for_run
from app.services.gst_validator import fy_periods, period_end_date, period_to_fy
from app.services.recon_1v3b import run_gstr1_vs_3b_reconciliation
from app.services.recon_2bvpr import run_gstr2b_vs_pr_reconciliation
from app.services.recon_gstr9 import run_gstr9_workings
from app.services.recon_itc import run_itc_reconciliation
from app.services.rule_engine import get_effective_rule


def _latest_parsed_file_ids(
    db: Session,
    client_id: int,
    gstin_id: int,
    tax_period: str,
    return_type: str,
) -> List[int]:
    latest = (
        db.query(UploadedFile)
        .filter(
            UploadedFile.client_id == client_id,
            UploadedFile.gstin_id == gstin_id,
            UploadedFile.tax_period == tax_period,
            UploadedFile.return_type == return_type,
            UploadedFile.status == "PARSED",
            UploadedFile.file_format != "ZIP",
        )
        .order_by(UploadedFile.created_at.desc(), UploadedFile.id.desc())
        .first()
    )
    return [latest.id] if latest else []


def execute_reconciliation_run(
    db: Session,
    *,
    client_id: int,
    gstin_id: int,
    tax_period: str,
    financial_year: Optional[str],
    run_type: str,
    user_id: int,
    tolerance_overrides: Optional[dict] = None,
    itc_params: Optional[dict] = None,
) -> ReconciliationRun:
    """
    Execute an idempotent, versioned reconciliation run without overwriting previous runs.
    """
    is_annual = run_type == "GSTR9" or tax_period.upper() == "ANNUAL"
    fy = financial_year or (period_to_fy(tax_period) if not is_annual else "2025-26")
    effective_date = period_end_date(tax_period) if not is_annual else period_end_date(fy_periods(fy)[-1])

    rule_ver = get_effective_rule(db, effective_date)
    config = dict(rule_ver.config_json)
    if tolerance_overrides:
        tol = dict(config.get("matching_tolerances", {}))
        for k, v in tolerance_overrides.items():
            if v is not None:
                tol[k] = str(v) if isinstance(v, (Decimal, float)) else v
        config["matching_tolerances"] = tol

    # Compute next run_number for history tracking
    last_run = (
        db.query(ReconciliationRun)
        .filter(
            ReconciliationRun.client_id == client_id,
            ReconciliationRun.gstin_id == gstin_id,
            ReconciliationRun.tax_period == ("ANNUAL" if is_annual else tax_period),
        )
        .order_by(ReconciliationRun.run_number.desc())
        .first()
    )
    next_num = (last_run.run_number + 1) if last_run else 1

    # Snapshot input files
    periods_to_snap = fy_periods(fy) if is_annual else [tax_period]
    input_snapshot: Dict[str, List[dict]] = {}
    file_ids_by_rt: Dict[str, List[int]] = {"GSTR1": [], "GSTR3B": [], "GSTR2B": [], "PURCHASE_REGISTER": []}
    for p in periods_to_snap:
        for rt in file_ids_by_rt.keys():
            fids = _latest_parsed_file_ids(db, client_id, gstin_id, p, rt)
            file_ids_by_rt[rt].extend(fids)
            for fid in fids:
                uf = db.query(UploadedFile).filter(UploadedFile.id == fid).first()
                if uf:
                    input_snapshot.setdefault(rt, []).append(
                        {"file_id": uf.id, "filename": uf.original_filename, "sha256": uf.sha256_hash, "period": p}
                    )

    run = ReconciliationRun(
        client_id=client_id,
        gstin_id=gstin_id,
        financial_year=fy,
        tax_period="ANNUAL" if is_annual else tax_period,
        run_number=next_num,
        run_type=run_type,
        rule_version_id=rule_ver.id,
        config_snapshot_json=config,
        input_files_snapshot_json=input_snapshot,
        summary_metrics_json={},
        status="COMPLETED",
        triggered_by=user_id,
    )
    db.add(run)
    db.flush()

    r1v3b_results: List[Gstr1Vs3bResult] = []
    m2bvpr_results: List[Gstr2bVsPrMatch] = []
    itc_results: List[ItcReconciliationItem] = []
    gstr9_results: List[Gstr9Working] = []

    if run_type in ("FULL", "GSTR1_VS_3B") and not is_annual:
        r1v3b_results = run_gstr1_vs_3b_reconciliation(
            db,
            run_id=run.id,
            client_id=client_id,
            gstin_id=gstin_id,
            tax_period=tax_period,
            rule_config=config,
            gstr1_file_ids=file_ids_by_rt["GSTR1"],
            gstr3b_file_ids=file_ids_by_rt["GSTR3B"],
        )

    if run_type in ("FULL", "GSTR2B_VS_PR") and not is_annual:
        m2bvpr_results = run_gstr2b_vs_pr_reconciliation(
            db,
            run_id=run.id,
            client_id=client_id,
            gstin_id=gstin_id,
            tax_period=tax_period,
            rule_config=config,
            gstr2b_file_ids=file_ids_by_rt["GSTR2B"],
            pr_file_ids=file_ids_by_rt["PURCHASE_REGISTER"],
        )

    if run_type in ("FULL", "ITC") and not is_annual:
        itc_results = run_itc_reconciliation(
            db,
            run_id=run.id,
            client_id=client_id,
            gstin_id=gstin_id,
            tax_period=tax_period,
            rule_config=config,
            gstr2b_file_ids=file_ids_by_rt["GSTR2B"],
            pr_file_ids=file_ids_by_rt["PURCHASE_REGISTER"],
            gstr3b_file_ids=file_ids_by_rt["GSTR3B"],
            itc_params=itc_params,
        )

    if run_type in ("FULL", "GSTR9"):
        gstr9_results = run_gstr9_workings(
            db,
            run_id=run.id,
            client_id=client_id,
            gstin_id=gstin_id,
            financial_year=fy,
            rule_config=config,
        )

    exceptions = generate_exceptions_for_run(
        db,
        run_id=run.id,
        client_id=client_id,
        gstin_id=gstin_id,
        tax_period=run.tax_period,
        r1v3b_results=r1v3b_results,
        m2bvpr_results=m2bvpr_results,
        itc_results=itc_results,
    )

    matched_2b = sum(1 for m in m2bvpr_results if m.match_status in ("EXACT", "TOLERANCE_MATCH", "MANUAL_MATCHED"))
    mismatched_2b = sum(1 for m in m2bvpr_results if m.match_status in ("VALUE_MISMATCH", "TAX_MISMATCH", "PROBABLE", "DUPLICATE"))
    missing_2b = sum(1 for m in m2bvpr_results if m.match_status in ("MISSING_IN_BOOKS", "MISSING_IN_2B"))

    total_taxable_diff = sum((abs(to_decimal(r.diff_taxable)) for r in r1v3b_results if r.status != "INFO_ONLY"), ZERO) + sum(
        (abs(to_decimal(m.diff_taxable)) for m in m2bvpr_results), ZERO
    )
    total_tax_diff = sum(
        (abs(to_decimal(r.diff_igst) + to_decimal(r.diff_cgst) + to_decimal(r.diff_sgst) + to_decimal(r.diff_cess)) for r in r1v3b_results if r.status != "INFO_ONLY"),
        ZERO,
    ) + sum(
        (abs(to_decimal(m.diff_igst) + to_decimal(m.diff_cgst) + to_decimal(m.diff_sgst) + to_decimal(m.diff_cess)) for m in m2bvpr_results),
        ZERO,
    )

    high_risk_count = sum(1 for e in exceptions if e.risk_level == "HIGH" and e.status not in ("RESOLVED", "ACCEPTED"))

    run.summary_metrics_json = {
        "gstr1_vs_3b_rows": len(r1v3b_results),
        "gstr1_vs_3b_mismatches": sum(1 for r in r1v3b_results if r.status == "MISMATCHED"),
        "gstr2b_vs_pr_total": len(m2bvpr_results),
        "matched_count": matched_2b,
        "mismatched_count": mismatched_2b,
        "missing_count": missing_2b,
        "itc_items_count": len(itc_results),
        "gstr9_tables_count": len(gstr9_results),
        "exceptions_total": len(exceptions),
        "high_risk_exceptions": high_risk_count,
        "total_taxable_diff": str(total_taxable_diff),
        "total_tax_diff": str(total_tax_diff),
        "disclaimer": config.get("disclaimer"),
    }

    log_audit(
        db,
        user_id=user_id,
        client_id=client_id,
        entity_type="reconciliation_run",
        entity_id=run.id,
        action="RUN_COMPLETED",
        summary=f"Executed {run_type} reconciliation Run #{run.run_number} for period {run.tax_period} (FY {fy})",
        after_json=run.summary_metrics_json,
    )
    db.flush()
    return run


def compare_runs(db: Session, run_a: ReconciliationRun, run_b: ReconciliationRun) -> dict:
    """Compare two historical reconciliation runs: changed source files and metric deltas."""
    files_a = {
        rt: {f["file_id"]: f["sha256"] for f in flist}
        for rt, flist in (run_a.input_files_snapshot_json or {}).items()
    }
    files_b = {
        rt: {f["file_id"]: f["sha256"] for f in flist}
        for rt, flist in (run_b.input_files_snapshot_json or {}).items()
    }
    changed_sources = []
    for rt in sorted(set(files_a.keys()) | set(files_b.keys())):
        if files_a.get(rt) != files_b.get(rt):
            changed_sources.append({"return_type": rt, "run_a": files_a.get(rt, {}), "run_b": files_b.get(rt, {})})

    ma = run_a.summary_metrics_json or {}
    mb = run_b.summary_metrics_json or {}
    metric_keys = [
        "matched_count",
        "mismatched_count",
        "missing_count",
        "exceptions_total",
        "high_risk_exceptions",
        "total_taxable_diff",
        "total_tax_diff",
    ]
    metric_diffs = {}
    for k in metric_keys:
        va = to_decimal(ma.get(k, 0))
        vb = to_decimal(mb.get(k, 0))
        metric_diffs[k] = {"run_a": str(va), "run_b": str(vb), "delta": str(vb - va)}

    return {
        "run_a_id": run_a.id,
        "run_a_number": run_a.run_number,
        "run_b_id": run_b.id,
        "run_b_number": run_b.run_number,
        "changed_source_files": changed_sources,
        "metric_deltas": metric_diffs,
    }
