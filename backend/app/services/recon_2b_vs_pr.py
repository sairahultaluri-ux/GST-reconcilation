from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.exception import ExceptionItem
from app.models.reconciliation import Recon2BvsPRMatch, ReconciliationRun
from app.models.records import GSTR2BRecord, PurchaseRegisterRecord
from app.services.audit_service import record_audit_log
from app.services.recon_helpers import (
    build_batch_manifest_entry,
    create_exception,
    get_active_rule_set,
    get_client_settings_or_default,
    get_latest_parsed_batch,
    is_within_tolerance,
    next_run_number,
)


def _match_key(supplier_gstin: Optional[str], boe: Optional[str], norm_inv: str, doc_type: str) -> Tuple[str, str, str]:
    party = (supplier_gstin or boe or "NO_GSTIN").upper()
    dt = "CN" if doc_type in ("C", "CN", "CREDIT NOTE") else ("DN" if doc_type in ("D", "DN", "DEBIT NOTE") else doc_type)
    return (party, norm_inv, dt)


def _build_trace(rec_2b: Optional[GSTR2BRecord], rec_pr: Optional[PurchaseRegisterRecord]) -> Dict[str, Any]:
    return {
        "gstr2b_ref": rec_2b.raw_record_ref if rec_2b else None,
        "gstr2b_table": rec_2b.return_table if rec_2b else None,
        "gstr2b_sheet": rec_2b.source_sheet if rec_2b else None,
        "gstr2b_row": rec_2b.source_row_number if rec_2b else None,
        "pr_ref": rec_pr.raw_record_ref if rec_pr else None,
        "pr_voucher": rec_pr.voucher_number if rec_pr else None,
        "pr_sheet": rec_pr.source_sheet if rec_pr else None,
        "pr_row": rec_pr.source_row_number if rec_pr else None,
    }


def _evaluate_pair(
    r2b: GSTR2BRecord,
    rpr: PurchaseRegisterRecord,
    amt_tol: Decimal,
    pct_tol: Decimal,
    date_tol_days: int,
) -> Tuple[str, Decimal, List[str]]:
    reasons: List[str] = []
    d_tx = r2b.taxable_value - rpr.taxable_value
    d_i = r2b.igst - rpr.igst
    d_c = r2b.cgst - rpr.cgst
    d_s = r2b.sgst - rpr.sgst
    d_cs = r2b.cess - rpr.cess

    exact_amounts = all(v == Decimal("0.00") for v in (d_tx, d_i, d_c, d_s, d_cs))
    tol_amounts = (
        is_within_tolerance(d_tx, rpr.taxable_value, amt_tol, pct_tol)
        and is_within_tolerance(d_i, rpr.igst, amt_tol, pct_tol)
        and is_within_tolerance(d_c, rpr.cgst, amt_tol, pct_tol)
        and is_within_tolerance(d_s, rpr.sgst, amt_tol, pct_tol)
        and is_within_tolerance(d_cs, rpr.cess, amt_tol, pct_tol)
    )

    date_diff_days: Optional[int] = None
    if r2b.invoice_date and rpr.invoice_date:
        date_diff_days = abs((r2b.invoice_date - rpr.invoice_date).days)

    if d_tx != 0:
        reasons.append(f"Taxable diff ₹{d_tx}")
    if d_i != 0:
        reasons.append(f"IGST diff ₹{d_i}")
    if d_c != 0:
        reasons.append(f"CGST diff ₹{d_c}")
    if d_s != 0:
        reasons.append(f"SGST diff ₹{d_s}")
    if d_cs != 0:
        reasons.append(f"Cess diff ₹{d_cs}")
    if date_diff_days is not None and date_diff_days > date_tol_days:
        reasons.append(f"Invoice date diff {date_diff_days} days (> {date_tol_days}d tolerance)")

    if exact_amounts and (date_diff_days is None or date_diff_days == 0):
        return "EXACT_MATCH", Decimal("100.00"), []
    if tol_amounts and (date_diff_days is None or date_diff_days <= date_tol_days):
        return "TOLERANCE_MATCH", Decimal("95.00"), reasons or ["Within configured tolerance"]
    return "VALUE_TAX_MISMATCH", Decimal("82.00"), reasons


def run_gstr2b_vs_pr(
    db: Session,
    *,
    client_id: int,
    gstin_id: int,
    financial_year: str,
    tax_period: str,
    executed_by_id: int,
    rule_set_version: Optional[str] = None,
    amount_tolerance: Optional[Decimal] = None,
    percentage_tolerance: Optional[Decimal] = None,
    date_tolerance_days: Optional[int] = None,
) -> ReconciliationRun:
    batch_2b = get_latest_parsed_batch(db, client_id, gstin_id, "GSTR2B", financial_year, tax_period)
    batch_pr = get_latest_parsed_batch(db, client_id, gstin_id, "PURCHASE_REGISTER", financial_year, tax_period)
    if not batch_2b or not batch_pr:
        missing = []
        if not batch_2b:
            missing.append("GSTR-2B")
        if not batch_pr:
            missing.append("Purchase Register")
        raise ValueError(
            f"Cannot run GSTR-2B vs Purchase Register reconciliation: missing parsed upload(s) for {', '.join(missing)} "
            f"(Period {tax_period}, FY {financial_year})."
        )

    settings_obj = get_client_settings_or_default(db, client_id)
    amt_tol = amount_tolerance if amount_tolerance is not None else settings_obj.amount_tolerance
    pct_tol = percentage_tolerance if percentage_tolerance is not None else settings_obj.percentage_tolerance
    date_tol = date_tolerance_days if date_tolerance_days is not None else settings_obj.date_tolerance_days
    rule_set = get_active_rule_set(db, rule_set_version or settings_obj.active_rule_set_version)

    recs_2b = db.query(GSTR2BRecord).filter(GSTR2BRecord.upload_batch_id == batch_2b.id).order_by(GSTR2BRecord.id).all()
    recs_pr = db.query(PurchaseRegisterRecord).filter(PurchaseRegisterRecord.upload_batch_id == batch_pr.id).order_by(PurchaseRegisterRecord.id).all()

    run = ReconciliationRun(
        client_id=client_id,
        gstin_id=gstin_id,
        recon_type="GSTR2B_VS_PR",
        financial_year=financial_year,
        tax_period=tax_period,
        run_number=next_run_number(db, client_id, gstin_id, "GSTR2B_VS_PR", financial_year, tax_period),
        status="COMPLETED",
        rule_set_version=rule_set.version,
        source_file_manifest={
            "GSTR2B": build_batch_manifest_entry(batch_2b),
            "PURCHASE_REGISTER": build_batch_manifest_entry(batch_pr),
        },
        config_snapshot={
            "amount_tolerance": str(amt_tol),
            "percentage_tolerance": str(pct_tol),
            "date_tolerance_days": date_tol,
        },
        executed_by_id=executed_by_id,
    )
    db.add(run)
    db.flush()

    counts: Dict[str, int] = {
        "EXACT_MATCH": 0,
        "TOLERANCE_MATCH": 0,
        "PROBABLE_MATCH": 0,
        "VALUE_TAX_MISMATCH": 0,
        "MISSING_IN_BOOKS": 0,
        "MISSING_IN_2B": 0,
        "DUPLICATE_IN_BOOKS": 0,
        "DUPLICATE_IN_2B": 0,
    }
    total_taxable_diff = Decimal("0.00")
    total_tax_diff = Decimal("0.00")

    def add_match_row(
        category: str,
        confidence: Decimal,
        r2b: Optional[GSTR2BRecord],
        rpr: Optional[PurchaseRegisterRecord],
        reasons: Optional[str] = None,
    ) -> Recon2BvsPRMatch:
        nonlocal total_taxable_diff, total_tax_diff
        tx2 = r2b.taxable_value if r2b else Decimal("0.00")
        txp = rpr.taxable_value if rpr else Decimal("0.00")
        i2 = r2b.igst if r2b else Decimal("0.00")
        ip = rpr.igst if rpr else Decimal("0.00")
        c2 = r2b.cgst if r2b else Decimal("0.00")
        cp = rpr.cgst if rpr else Decimal("0.00")
        s2 = r2b.sgst if r2b else Decimal("0.00")
        sp = rpr.sgst if rpr else Decimal("0.00")
        cs2 = r2b.cess if r2b else Decimal("0.00")
        csp = rpr.cess if rpr else Decimal("0.00")
        d_tx = tx2 - txp
        d_i = i2 - ip
        d_c = c2 - cp
        d_s = s2 - sp
        d_cs = cs2 - csp
        d_tot = d_i + d_c + d_s + d_cs

        if category not in ("EXACT_MATCH", "TOLERANCE_MATCH"):
            total_taxable_diff += abs(d_tx)
            total_tax_diff += abs(d_tot)
        counts[category] = counts.get(category, 0) + 1

        m = Recon2BvsPRMatch(
            run_id=run.id,
            client_id=client_id,
            gstin_id=gstin_id,
            financial_year=financial_year,
            tax_period=tax_period,
            gstr2b_record_id=r2b.id if r2b else None,
            pr_record_id=rpr.id if rpr else None,
            match_category=category,
            confidence_score=confidence,
            supplier_gstin=(r2b.supplier_gstin if r2b else None) or (rpr.supplier_gstin if rpr else None),
            supplier_name=(r2b.supplier_name if r2b else None) or (rpr.supplier_name if rpr else None),
            doc_type=(r2b.doc_type if r2b else rpr.doc_type if rpr else "INV"),
            invoice_number_2b=r2b.invoice_number if r2b else None,
            invoice_number_pr=rpr.invoice_number if rpr else None,
            invoice_date_2b=r2b.invoice_date.isoformat() if r2b and r2b.invoice_date else None,
            invoice_date_pr=rpr.invoice_date.isoformat() if rpr and rpr.invoice_date else None,
            taxable_2b=tx2,
            taxable_pr=txp,
            igst_2b=i2,
            igst_pr=ip,
            cgst_2b=c2,
            cgst_pr=cp,
            sgst_2b=s2,
            sgst_pr=sp,
            cess_2b=cs2,
            cess_pr=csp,
            diff_taxable=d_tx,
            diff_igst=d_i,
            diff_cgst=d_c,
            diff_sgst=d_s,
            diff_cess=d_cs,
            diff_total_tax=d_tot,
            mismatch_reasons=reasons,
            is_manual=False,
            source_trace=_build_trace(r2b, rpr),
        )
        db.add(m)
        db.flush()
        return m

    # Separate duplicates first so they are explicitly flagged and not silently merged
    pr_by_key: Dict[Tuple[str, str, str], List[PurchaseRegisterRecord]] = {}
    clean_pr: List[PurchaseRegisterRecord] = []
    for rpr in recs_pr:
        if rpr.is_duplicate_in_source:
            add_match_row(
                "DUPLICATE_IN_BOOKS",
                Decimal("0.00"),
                None,
                rpr,
                f"Duplicate invoice '{rpr.invoice_number}' for supplier {rpr.supplier_gstin or 'N/A'} in Purchase Register",
            )
            create_exception(
                db,
                client_id=client_id,
                gstin_id=gstin_id,
                run_id=run.id,
                recon_type="GSTR2B_VS_PR",
                financial_year=financial_year,
                tax_period=tax_period,
                category="DUPLICATE",
                title=f"Duplicate Invoice in Books: {rpr.invoice_number}",
                reason=f"Purchase Register contains duplicate entry for invoice {rpr.invoice_number} ({rpr.supplier_gstin}).",
                taxable_diff=rpr.taxable_value,
                tax_diff=rpr.total_tax,
                source_references=_build_trace(None, rpr),
                actor_id=executed_by_id,
            )
        else:
            clean_pr.append(rpr)
            k = _match_key(rpr.supplier_gstin, rpr.boe_number, rpr.normalized_invoice_number, rpr.doc_type)
            pr_by_key.setdefault(k, []).append(rpr)

    used_pr_ids: set[int] = set()
    unmatched_2b: List[GSTR2BRecord] = []

    for r2b in recs_2b:
        if r2b.is_duplicate_in_source:
            add_match_row(
                "DUPLICATE_IN_2B",
                Decimal("0.00"),
                r2b,
                None,
                f"Duplicate invoice '{r2b.invoice_number}' for supplier {r2b.supplier_gstin or 'N/A'} in GSTR-2B",
            )
            create_exception(
                db,
                client_id=client_id,
                gstin_id=gstin_id,
                run_id=run.id,
                recon_type="GSTR2B_VS_PR",
                financial_year=financial_year,
                tax_period=tax_period,
                category="DUPLICATE",
                title=f"Duplicate Invoice in GSTR-2B: {r2b.invoice_number}",
                reason=f"GSTR-2B contains duplicate entry for invoice {r2b.invoice_number} ({r2b.supplier_gstin}).",
                taxable_diff=r2b.taxable_value,
                tax_diff=r2b.total_tax,
                source_references=_build_trace(r2b, None),
                actor_id=executed_by_id,
            )
            continue

        k = _match_key(r2b.supplier_gstin, r2b.boe_number, r2b.normalized_invoice_number, r2b.doc_type)
        candidates = [c for c in pr_by_key.get(k, []) if c.id not in used_pr_ids]
        if candidates:
            rpr = candidates[0]
            used_pr_ids.add(rpr.id)
            cat, conf, reasons = _evaluate_pair(r2b, rpr, amt_tol, pct_tol, date_tol)
            reason_str = "; ".join(reasons) if reasons else None
            add_match_row(cat, conf, r2b, rpr, reason_str)
            if cat == "VALUE_TAX_MISMATCH":
                create_exception(
                    db,
                    client_id=client_id,
                    gstin_id=gstin_id,
                    run_id=run.id,
                    recon_type="GSTR2B_VS_PR",
                    financial_year=financial_year,
                    tax_period=tax_period,
                    category="MISMATCHED",
                    title=f"2B vs Books Mismatch: {r2b.invoice_number} ({r2b.supplier_gstin or 'Import'})",
                    reason=reason_str or "Taxable/tax or date mismatch",
                    taxable_diff=r2b.taxable_value - rpr.taxable_value,
                    tax_diff=r2b.total_tax - rpr.total_tax,
                    source_references=_build_trace(r2b, rpr),
                    actor_id=executed_by_id,
                )
        else:
            unmatched_2b.append(r2b)

    # Pass 2: Probable matching by same supplier GSTIN + invoice similarity or same amount + close date
    remaining_pr = [p for p in clean_pr if p.id not in used_pr_ids]
    still_unmatched_2b: List[GSTR2BRecord] = []

    for r2b in unmatched_2b:
        best_pr: Optional[PurchaseRegisterRecord] = None
        best_score = Decimal("0.00")
        best_reason = ""
        for rpr in remaining_pr:
            if rpr.id in used_pr_ids:
                continue
            if (r2b.supplier_gstin or "") != (rpr.supplier_gstin or ""):
                continue
            if r2b.doc_type != rpr.doc_type:
                continue
            inv_sim = SequenceMatcher(None, r2b.normalized_invoice_number, rpr.normalized_invoice_number).ratio()
            amt_close = is_within_tolerance(r2b.taxable_value - rpr.taxable_value, rpr.taxable_value, amt_tol, pct_tol)
            date_close = (
                r2b.invoice_date is not None
                and rpr.invoice_date is not None
                and abs((r2b.invoice_date - rpr.invoice_date).days) <= max(date_tol, 5)
            )
            if inv_sim >= 0.70 or (amt_close and date_close):
                score = Decimal(str(round(max(inv_sim * 80, 65 if amt_close else 50), 2)))
                if score > best_score:
                    best_score = score
                    best_pr = rpr
                    best_reason = (
                        f"Probable match (Invoice similarity {round(inv_sim * 100)}%: "
                        f"2B '{r2b.invoice_number}' vs Books '{rpr.invoice_number}')"
                    )
        if best_pr:
            used_pr_ids.add(best_pr.id)
            add_match_row("PROBABLE_MATCH", best_score, r2b, best_pr, best_reason)
            create_exception(
                db,
                client_id=client_id,
                gstin_id=gstin_id,
                run_id=run.id,
                recon_type="GSTR2B_VS_PR",
                financial_year=financial_year,
                tax_period=tax_period,
                category="MANUAL_REVIEW",
                title=f"Probable Match Needs Confirmation: {r2b.invoice_number} vs {best_pr.invoice_number}",
                reason=best_reason,
                taxable_diff=r2b.taxable_value - best_pr.taxable_value,
                tax_diff=r2b.total_tax - best_pr.total_tax,
                source_references=_build_trace(r2b, best_pr),
                actor_id=executed_by_id,
            )
        else:
            still_unmatched_2b.append(r2b)

    # Pass 3: Missing in Books & Missing in 2B
    for r2b in still_unmatched_2b:
        reason = f"Invoice '{r2b.invoice_number}' from {r2b.supplier_gstin or 'Import'} appears in GSTR-2B ({r2b.return_table}) but is missing in Purchase Register."
        add_match_row("MISSING_IN_BOOKS", Decimal("0.00"), r2b, None, reason)
        create_exception(
            db,
            client_id=client_id,
            gstin_id=gstin_id,
            run_id=run.id,
            recon_type="GSTR2B_VS_PR",
            financial_year=financial_year,
            tax_period=tax_period,
            category="MISSING",
            title=f"Missing in Books: {r2b.invoice_number} ({r2b.supplier_gstin or 'Import'})",
            reason=reason,
            taxable_diff=r2b.taxable_value,
            tax_diff=r2b.total_tax,
            source_references=_build_trace(r2b, None),
            actor_id=executed_by_id,
        )

    for rpr in clean_pr:
        if rpr.id in used_pr_ids:
            continue
        reason = f"Invoice '{rpr.invoice_number}' from {rpr.supplier_gstin or 'Vendor'} is recorded in Purchase Register but not reflected in GSTR-2B for {tax_period}."
        add_match_row("MISSING_IN_2B", Decimal("0.00"), None, rpr, reason)
        create_exception(
            db,
            client_id=client_id,
            gstin_id=gstin_id,
            run_id=run.id,
            recon_type="GSTR2B_VS_PR",
            financial_year=financial_year,
            tax_period=tax_period,
            category="MISSING",
            title=f"Missing in GSTR-2B: {rpr.invoice_number} ({rpr.supplier_gstin or 'Vendor'})",
            reason=reason,
            taxable_diff=-rpr.taxable_value,
            tax_diff=-rpr.total_tax,
            source_references=_build_trace(None, rpr),
            actor_id=executed_by_id,
        )

    run.summary_metrics = {
        "total_2b_records": len(recs_2b),
        "total_pr_records": len(recs_pr),
        "counts": counts,
        "total_taxable_diff": str(total_taxable_diff),
        "total_tax_diff": str(total_tax_diff),
    }
    db.commit()
    db.refresh(run)
    return run


def apply_manual_match(
    db: Session,
    *,
    run: ReconciliationRun,
    gstr2b_record_id: int,
    pr_record_id: int,
    reason: str,
    actor_id: int,
) -> Recon2BvsPRMatch:
    r2b = db.query(GSTR2BRecord).filter(GSTR2BRecord.id == gstr2b_record_id, GSTR2BRecord.client_id == run.client_id).first()
    rpr = db.query(PurchaseRegisterRecord).filter(PurchaseRegisterRecord.id == pr_record_id, PurchaseRegisterRecord.client_id == run.client_id).first()
    if not r2b or not rpr:
        raise ValueError("Selected GSTR-2B or Purchase Register record not found for this client")

    # Remove old unmatched rows for these records inside this run
    existing_rows = (
        db.query(Recon2BvsPRMatch)
        .filter(
            Recon2BvsPRMatch.run_id == run.id,
            (Recon2BvsPRMatch.gstr2b_record_id == r2b.id) | (Recon2BvsPRMatch.pr_record_id == rpr.id),
        )
        .all()
    )
    for er in existing_rows:
        db.delete(er)

    d_tx = r2b.taxable_value - rpr.taxable_value
    d_i = r2b.igst - rpr.igst
    d_c = r2b.cgst - rpr.cgst
    d_s = r2b.sgst - rpr.sgst
    d_cs = r2b.cess - rpr.cess
    d_tot = d_i + d_c + d_s + d_cs

    manual_row = Recon2BvsPRMatch(
        run_id=run.id,
        client_id=run.client_id,
        gstin_id=run.gstin_id,
        financial_year=run.financial_year,
        tax_period=run.tax_period,
        gstr2b_record_id=r2b.id,
        pr_record_id=rpr.id,
        match_category="MANUAL_MATCH",
        confidence_score=Decimal("100.00"),
        supplier_gstin=r2b.supplier_gstin or rpr.supplier_gstin,
        supplier_name=r2b.supplier_name or rpr.supplier_name,
        doc_type=r2b.doc_type,
        invoice_number_2b=r2b.invoice_number,
        invoice_number_pr=rpr.invoice_number,
        invoice_date_2b=r2b.invoice_date.isoformat() if r2b.invoice_date else None,
        invoice_date_pr=rpr.invoice_date.isoformat() if rpr.invoice_date else None,
        taxable_2b=r2b.taxable_value,
        taxable_pr=rpr.taxable_value,
        igst_2b=r2b.igst,
        igst_pr=rpr.igst,
        cgst_2b=r2b.cgst,
        cgst_pr=rpr.cgst,
        sgst_2b=r2b.sgst,
        sgst_pr=rpr.sgst,
        cess_2b=r2b.cess,
        cess_pr=rpr.cess,
        diff_taxable=d_tx,
        diff_igst=d_i,
        diff_cgst=d_c,
        diff_sgst=d_s,
        diff_cess=d_cs,
        diff_total_tax=d_tot,
        mismatch_reasons=f"Manually matched: {reason}",
        is_manual=True,
        manual_reason=reason,
        matched_by_id=actor_id,
        source_trace=_build_trace(r2b, rpr),
    )
    db.add(manual_row)

    # Mark related open exceptions in this run as RESOLVED if matching
    related_excs = (
        db.query(ExceptionItem)
        .filter(ExceptionItem.run_id == run.id, ExceptionItem.status.in_(["OPEN", "IN_REVIEW"]))
        .all()
    )
    for exc in related_excs:
        refs = exc.source_references or {}
        if refs.get("gstr2b_ref") == r2b.raw_record_ref or refs.get("pr_ref") == rpr.raw_record_ref:
            exc.status = "RESOLVED"
            exc.resolved_by_id = actor_id
            exc.reviewer_comments = f"Resolved via Manual Match: {reason}"

    record_audit_log(
        db,
        action="MANUAL_MATCH",
        entity_type="Recon2BvsPRMatch",
        entity_id=str(run.id),
        user_id=actor_id,
        client_id=run.client_id,
        details={"gstr2b_record_id": r2b.id, "pr_record_id": rpr.id, "reason": reason},
    )
    db.commit()
    db.refresh(manual_row)
    return manual_row
