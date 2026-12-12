from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.reconciliation import ITCRuleComputation, ITCWorking, ReconciliationRun
from app.models.records import GSTR2BRecord, GSTR3BSummary, PurchaseRegisterRecord
from app.services.normalizer import to_decimal
from app.services.recon_helpers import (
    build_batch_manifest_entry,
    create_exception,
    get_active_rule_set,
    get_client_settings_or_default,
    get_latest_parsed_batch,
    next_run_number,
)


def run_itc_reconciliation(
    db: Session,
    *,
    client_id: int,
    gstin_id: int,
    financial_year: str,
    tax_period: str,
    executed_by_id: int,
    rule_set_version: Optional[str] = None,
) -> ReconciliationRun:
    batch_2b = get_latest_parsed_batch(db, client_id, gstin_id, "GSTR2B", financial_year, tax_period)
    batch_pr = get_latest_parsed_batch(db, client_id, gstin_id, "PURCHASE_REGISTER", financial_year, tax_period)
    batch_3b = get_latest_parsed_batch(db, client_id, gstin_id, "GSTR3B", financial_year, tax_period)
    if not batch_2b and not batch_pr:
        raise ValueError("Cannot run ITC reconciliation: upload at least GSTR-2B or Purchase Register for this period.")

    settings_obj = get_client_settings_or_default(db, client_id)
    rule_set = get_active_rule_set(db, rule_set_version or settings_obj.active_rule_set_version)
    r37_days = settings_obj.rule_37_days

    recs_2b = db.query(GSTR2BRecord).filter(GSTR2BRecord.upload_batch_id == batch_2b.id).all() if batch_2b else []
    recs_pr = db.query(PurchaseRegisterRecord).filter(PurchaseRegisterRecord.upload_batch_id == batch_pr.id).all() if batch_pr else []
    g3b_rows = db.query(GSTR3BSummary).filter(GSTR3BSummary.upload_batch_id == batch_3b.id).all() if batch_3b else []

    g3b_claimed = Decimal("0.00")
    g3b_reversed = Decimal("0.00")
    for row in g3b_rows:
        rt = row.return_table.upper()
        tot = row.igst + row.cgst + row.sgst + row.cess
        if rt.startswith("4(A)"):
            g3b_claimed += tot
        elif rt.startswith("4(B)"):
            g3b_reversed += tot

    run = ReconciliationRun(
        client_id=client_id,
        gstin_id=gstin_id,
        recon_type="ITC",
        financial_year=financial_year,
        tax_period=tax_period,
        run_number=next_run_number(db, client_id, gstin_id, "ITC", financial_year, tax_period),
        status="COMPLETED",
        rule_set_version=rule_set.version,
        source_file_manifest={
            "GSTR2B": build_batch_manifest_entry(batch_2b),
            "PURCHASE_REGISTER": build_batch_manifest_entry(batch_pr),
            "GSTR3B": build_batch_manifest_entry(batch_3b),
        },
        config_snapshot={
            "rule_37_days": r37_days,
            "rule_43_useful_life_months": settings_obj.rule_43_useful_life_months,
            "note": "Legal ITC eligibility is NEVER determined solely from invoice presence; items default to PENDING_REVIEW for CA judgment.",
        },
        executed_by_id=executed_by_id,
    )
    db.add(run)
    db.flush()

    pr_map: Dict[tuple, PurchaseRegisterRecord] = {}
    for p in recs_pr:
        pr_map[(p.supplier_gstin or p.boe_number or "NO_GSTIN", p.normalized_invoice_number)] = p

    today = date.today()
    used_pr: set[int] = set()
    total_2b_itc = Decimal("0.00")
    total_books_itc = Decimal("0.00")
    rule37_flagged_total = Decimal("0.00")
    rule37_count = 0

    def _create_working(r2b: Optional[GSTR2BRecord], rpr: Optional[PurchaseRegisterRecord]) -> None:
        nonlocal total_2b_itc, total_books_itc, rule37_flagged_total, rule37_count
        itc_2b = r2b.total_tax if r2b else Decimal("0.00")
        itc_books = rpr.total_tax if rpr else Decimal("0.00")
        total_2b_itc += itc_2b
        total_books_itc += itc_books

        inv_dt = (rpr.invoice_date if rpr else None) or (r2b.invoice_date if r2b else None)
        days_elapsed = (today - inv_dt).days if inv_dt else 0
        pay_status = rpr.payment_status if rpr else "UNKNOWN"
        r37_flag = bool(rpr and pay_status != "PAID" and days_elapsed > r37_days and itc_books > 0)
        if r37_flag:
            rule37_flagged_total += itc_books
            rule37_count += 1

        # Never auto-determine legal eligibility solely from invoice presence
        classification = "PENDING_REVIEW"
        rule_ref = "Requires human eligibility verification u/s 16 & 17(5)"
        if r2b and (r2b.itc_availability_portal or "").upper() == "N":
            classification = "INELIGIBLE"
            rule_ref = f"Portal marked ITC unavailable: {r2b.portal_reason or 'GSTR-2B N'}"
        elif rpr and rpr.books_itc_eligibility_hint in ("INELIGIBLE", "BLOCKED", "REVERSED", "RECLAIMED"):
            classification = rpr.books_itc_eligibility_hint
            rule_ref = "Books classification hint (pending reviewer confirmation)"
        elif r37_flag:
            rule_ref = f"Rule 37 check: Unpaid > {r37_days} days ({days_elapsed}d)"

        w = ITCWorking(
            run_id=run.id,
            client_id=client_id,
            gstin_id=gstin_id,
            financial_year=financial_year,
            tax_period=tax_period,
            gstr2b_record_id=r2b.id if r2b else None,
            pr_record_id=rpr.id if rpr else None,
            supplier_gstin=(r2b.supplier_gstin if r2b else None) or (rpr.supplier_gstin if rpr else None),
            supplier_name=(r2b.supplier_name if r2b else None) or (rpr.supplier_name if rpr else None),
            invoice_number=(r2b.invoice_number if r2b else rpr.invoice_number if rpr else None),
            invoice_date=inv_dt.isoformat() if inv_dt else None,
            itc_2b_amount=itc_2b,
            itc_books_amount=itc_books,
            itc_3b_claimed_amount=Decimal("0.00"),
            itc_reversed_amount=Decimal("0.00"),
            itc_reclaimed_amount=Decimal("0.00"),
            classification=classification,
            rule_reference=rule_ref,
            payment_status=pay_status,
            days_since_invoice=days_elapsed,
            rule_37_flagged=r37_flag,
            review_status="PENDING_HUMAN_REVIEW",
            source_trace={
                "gstr2b_ref": r2b.raw_record_ref if r2b else None,
                "pr_ref": rpr.raw_record_ref if rpr else None,
            },
        )
        db.add(w)

        if r37_flag:
            create_exception(
                db,
                client_id=client_id,
                gstin_id=gstin_id,
                run_id=run.id,
                recon_type="ITC",
                financial_year=financial_year,
                tax_period=tax_period,
                category="MANUAL_REVIEW",
                title=f"Rule 37 (> {r37_days}d Unpaid): {w.invoice_number}",
                reason=f"Invoice dated {w.invoice_date} is {days_elapsed} days old and marked {pay_status}; verify Rule 37 ITC reversal.",
                taxable_diff=Decimal("0.00"),
                tax_diff=itc_books,
                source_references=w.source_trace,
                actor_id=executed_by_id,
                risk_level="HIGH",
            )

    for r2b in recs_2b:
        k = (r2b.supplier_gstin or r2b.boe_number or "NO_GSTIN", r2b.normalized_invoice_number)
        rpr = pr_map.get(k)
        if rpr:
            used_pr.add(rpr.id)
        _create_working(r2b, rpr)

    for rpr in recs_pr:
        if rpr.id not in used_pr:
            _create_working(None, rpr)

    # Create Rule 37 auto-summary computation
    if rule37_count > 0:
        db.add(
            ITCRuleComputation(
                run_id=run.id,
                client_id=client_id,
                gstin_id=gstin_id,
                financial_year=financial_year,
                tax_period=tax_period,
                rule_code="RULE_37",
                inputs_payload={"threshold_days": r37_days, "flagged_invoice_count": rule37_count},
                computed_reversal_amount=rule37_flagged_total,
                computed_reclaim_amount=Decimal("0.00"),
                formula_breakdown={
                    "formula": f"Sum of ITC on unpaid invoices aged > {r37_days} days from invoice date",
                    "rule_reference": "CGST Rules, 2017 — Rule 37",
                    "flagged_itc_total": str(rule37_flagged_total),
                },
                review_status="PENDING_HUMAN_REVIEW",
                notes="Generated from Purchase Register payment status & invoice dates; verify actual payment dates before reversing in GSTR-3B.",
            )
        )

    diff_2b_vs_3b = total_2b_itc - g3b_claimed
    if batch_3b and abs(diff_2b_vs_3b) > settings_obj.amount_tolerance:
        create_exception(
            db,
            client_id=client_id,
            gstin_id=gstin_id,
            run_id=run.id,
            recon_type="ITC",
            financial_year=financial_year,
            tax_period=tax_period,
            category="MISMATCHED",
            title=f"Period ITC Variance: GSTR-2B vs GSTR-3B Table 4(A)",
            reason=f"GSTR-2B ITC ₹{total_2b_itc} vs GSTR-3B Table 4(A) claimed ₹{g3b_claimed} (Variance ₹{diff_2b_vs_3b}).",
            taxable_diff=Decimal("0.00"),
            tax_diff=diff_2b_vs_3b,
            source_references={"gstr2b_batch_id": batch_2b.id if batch_2b else None, "gstr3b_batch_id": batch_3b.id},
            actor_id=executed_by_id,
        )

    run.summary_metrics = {
        "itc_2b_available": str(total_2b_itc),
        "itc_books_recorded": str(total_books_itc),
        "itc_3b_claimed": str(g3b_claimed),
        "itc_3b_reversed": str(g3b_reversed),
        "variance_2b_vs_3b": str(diff_2b_vs_3b),
        "variance_books_vs_2b": str(total_books_itc - total_2b_itc),
        "rule_37_flagged_count": rule37_count,
        "rule_37_flagged_amount": str(rule37_flagged_total),
    }
    db.commit()
    db.refresh(run)
    return run


def compute_itc_rule_working(
    db: Session,
    *,
    client_id: int,
    gstin_id: int,
    financial_year: str,
    tax_period: str,
    run_id: Optional[int],
    rule_code: str,
    inputs: Dict[str, Any],
    notes: Optional[str],
    actor_id: int,
) -> ITCRuleComputation:
    settings_obj = get_client_settings_or_default(db, client_id)
    if not run_id:
        latest_run = (
            db.query(ReconciliationRun)
            .filter(
                ReconciliationRun.client_id == client_id,
                ReconciliationRun.gstin_id == gstin_id,
                ReconciliationRun.recon_type == "ITC",
                ReconciliationRun.financial_year == financial_year,
                ReconciliationRun.tax_period == tax_period,
            )
            .order_by(ReconciliationRun.id.desc())
            .first()
        )
        if not latest_run:
            latest_run = ReconciliationRun(
                client_id=client_id,
                gstin_id=gstin_id,
                recon_type="ITC",
                financial_year=financial_year,
                tax_period=tax_period,
                run_number=next_run_number(db, client_id, gstin_id, "ITC", financial_year, tax_period),
                status="COMPLETED",
                rule_set_version=settings_obj.active_rule_set_version,
                source_file_manifest={},
                config_snapshot={"manual_rule_working": True},
                summary_metrics={},
                executed_by_id=actor_id,
            )
            db.add(latest_run)
            db.flush()
        run_id = latest_run.id

    reversal = Decimal("0.00")
    reclaim = Decimal("0.00")
    breakdown: Dict[str, Any] = {}

    if rule_code == "RULE_37":
        unpaid_itc = to_decimal(inputs.get("unpaid_180_itc", 0))
        paid_after_reversal = to_decimal(inputs.get("subsequently_paid_itc", 0))
        reversal = unpaid_itc
        reclaim = paid_after_reversal
        breakdown = {
            "rule_reference": f"CGST Rule 37 (Threshold {settings_obj.rule_37_days} days)",
            "reversal": str(reversal),
            "reclaim": str(reclaim),
        }
    elif rule_code == "RULE_42":
        # T = Total ITC; T1 = non-business; T2 = exempt; T3 = blocked 17(5); C1 = T - (T1+T2+T3); T4 = exclusively taxable; C2 = C1 - T4
        # D1 = (E / F) * C2; D2 = 5% * C2 (if non-business use applies)
        T = to_decimal(inputs.get("total_input_tax_T", 0))
        T1 = to_decimal(inputs.get("non_business_T1", 0))
        T2 = to_decimal(inputs.get("exempt_supplies_itc_T2", 0))
        T3 = to_decimal(inputs.get("blocked_17_5_T3", 0))
        T4 = to_decimal(inputs.get("exclusively_taxable_T4", 0))
        E = to_decimal(inputs.get("exempt_turnover_E", 0))
        F = to_decimal(inputs.get("total_turnover_F", 0))
        non_biz_pct = to_decimal(inputs.get("non_business_pct_D2", "0.05"), precision=4)
        apply_d2 = bool(inputs.get("apply_non_business_5pct", False))

        C1 = max(T - (T1 + T2 + T3), Decimal("0.00"))
        C2 = max(C1 - T4, Decimal("0.00"))
        ratio = (E / F).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP) if F > 0 else Decimal("0.000000")
        D1 = (C2 * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        D2 = (C2 * non_biz_pct).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if apply_d2 else Decimal("0.00")
        reversal = D1 + D2
        breakdown = {
            "rule_reference": "CGST Rule 42 — Common Credit on Inputs & Input Services",
            "C1_credited_to_ecl": str(C1),
            "C2_common_credit": str(C2),
            "exempt_ratio_E_by_F": str(ratio),
            "D1_exempt_reversal": str(D1),
            "D2_non_business_reversal": str(D2),
            "total_reversal_D1_plus_D2": str(reversal),
        }
    elif rule_code == "RULE_43":
        # Tc = Common credit on capital goods; Tm = Tc / useful_life_months (default 60); Te = (E / F) * Tm
        Tc = to_decimal(inputs.get("common_capital_credit_Tc", 0))
        life_months = int(inputs.get("useful_life_months", settings_obj.rule_43_useful_life_months))
        E = to_decimal(inputs.get("exempt_turnover_E", 0))
        F = to_decimal(inputs.get("total_turnover_F", 0))
        Tm = (Tc / Decimal(life_months)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if life_months > 0 else Decimal("0.00")
        ratio = (E / F).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP) if F > 0 else Decimal("0.000000")
        Te = (Tm * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        reversal = Te
        breakdown = {
            "rule_reference": f"CGST Rule 43 — Capital Goods Common Credit ({life_months} months)",
            "Tm_monthly_common_credit": str(Tm),
            "exempt_ratio_E_by_F": str(ratio),
            "Te_monthly_attributable_reversal": str(Te),
        }

    comp = ITCRuleComputation(
        run_id=run_id,
        client_id=client_id,
        gstin_id=gstin_id,
        financial_year=financial_year,
        tax_period=tax_period,
        rule_code=rule_code,
        inputs_payload=inputs,
        computed_reversal_amount=reversal,
        computed_reclaim_amount=reclaim,
        formula_breakdown=breakdown,
        review_status="PENDING_HUMAN_REVIEW",
        notes=notes,
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return comp
