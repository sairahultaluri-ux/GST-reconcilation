from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.reconciliation import GSTR9Working, ITCRuleComputation, ReconciliationRun
from app.models.records import GSTR1Record, GSTR2BRecord, GSTR3BSummary, PurchaseRegisterRecord
from app.models.upload import UploadBatch
from app.services.recon_helpers import (
    create_exception,
    get_active_rule_set,
    get_client_settings_or_default,
    next_run_number,
)


def run_gstr9_reconciliation(
    db: Session,
    *,
    client_id: int,
    gstin_id: int,
    financial_year: str,
    executed_by_id: int,
    rule_set_version: Optional[str] = None,
) -> ReconciliationRun:
    settings_obj = get_client_settings_or_default(db, client_id)
    rule_set = get_active_rule_set(db, rule_set_version or settings_obj.active_rule_set_version)

    # Gather latest PARSED batch per (return_type, tax_period) for this FY
    batches = (
        db.query(UploadBatch)
        .filter(
            UploadBatch.client_id == client_id,
            UploadBatch.gstin_id == gstin_id,
            UploadBatch.financial_year == financial_year,
            UploadBatch.status == "PARSED",
        )
        .order_by(UploadBatch.id.asc())
        .all()
    )
    latest_by_type_period: Dict[tuple, UploadBatch] = {}
    for b in batches:
        latest_by_type_period[(b.return_type, b.tax_period)] = b

    if not latest_by_type_period:
        raise ValueError(f"No parsed upload batches found for Financial Year {financial_year} to build GSTR-9 workings.")

    g1_batch_ids = [b.id for (rt, _), b in latest_by_type_period.items() if rt == "GSTR1"]
    g3b_batch_ids = [b.id for (rt, _), b in latest_by_type_period.items() if rt == "GSTR3B"]
    g2b_batch_ids = [b.id for (rt, _), b in latest_by_type_period.items() if rt == "GSTR2B"]
    pr_batch_ids = [b.id for (rt, _), b in latest_by_type_period.items() if rt == "PURCHASE_REGISTER"]

    g1_rows = db.query(GSTR1Record).filter(GSTR1Record.upload_batch_id.in_(g1_batch_ids)).all() if g1_batch_ids else []
    g3b_rows = db.query(GSTR3BSummary).filter(GSTR3BSummary.upload_batch_id.in_(g3b_batch_ids)).all() if g3b_batch_ids else []
    g2b_rows = db.query(GSTR2BRecord).filter(GSTR2BRecord.upload_batch_id.in_(g2b_batch_ids)).all() if g2b_batch_ids else []
    pr_rows = db.query(PurchaseRegisterRecord).filter(PurchaseRegisterRecord.upload_batch_id.in_(pr_batch_ids)).all() if pr_batch_ids else []

    run = ReconciliationRun(
        client_id=client_id,
        gstin_id=gstin_id,
        recon_type="GSTR9",
        financial_year=financial_year,
        tax_period="ANNUAL",
        run_number=next_run_number(db, client_id, gstin_id, "GSTR9", financial_year, "ANNUAL"),
        status="COMPLETED",
        rule_set_version=rule_set.version,
        source_file_manifest={
            "periods_included": sorted({tp for (_, tp) in latest_by_type_period.keys()}),
            "batch_ids": [b.id for b in latest_by_type_period.values()],
        },
        config_snapshot={
            "disclaimer": "Annual reconciliation working papers only. Does NOT file GSTR-9 or certify legal correctness."
        },
        executed_by_id=executed_by_id,
    )
    db.add(run)
    db.flush()

    # Aggregate outward supplies
    g1_outward_taxable = Decimal("0.00")
    g1_outward_tax = Decimal("0.00")
    g1_zero_rated = Decimal("0.00")
    g1_nil_exempt_nongst = Decimal("0.00")
    g1_amendments_tx = Decimal("0.00")
    g1_amendments_tax = Decimal("0.00")
    g1_periods: Dict[str, str] = {}

    for r in g1_rows:
        tot_tax = r.igst + r.cgst + r.sgst + r.cess
        if r.is_amendment or r.return_table in ("9A", "9C"):
            g1_amendments_tx += r.taxable_value
            g1_amendments_tax += tot_tax
        elif r.return_table in ("6A", "6B", "6C"):
            g1_zero_rated += r.taxable_value
        elif r.return_table.startswith("8"):
            g1_nil_exempt_nongst += r.nil_exempt_non_gst or r.taxable_value
        elif not r.is_reverse_charge and r.return_table != "4B":
            g1_outward_taxable += r.taxable_value
            g1_outward_tax += tot_tax
        g1_periods[r.tax_period] = str(Decimal(g1_periods.get(r.tax_period, "0.00")) + r.taxable_value)

    g3b_31a_tx = Decimal("0.00")
    g3b_31a_tax = Decimal("0.00")
    g3b_31b_tx = Decimal("0.00")
    g3b_31ce_tx = Decimal("0.00")
    g3b_31d_tx = Decimal("0.00")
    g3b_31d_tax = Decimal("0.00")
    g3b_itc_4a = Decimal("0.00")
    g3b_itc_4b = Decimal("0.00")
    g3b_cash_paid = Decimal("0.00")
    g3b_itc_utilized = Decimal("0.00")

    for r in g3b_rows:
        rt = r.return_table.upper()
        tot_tax = r.igst + r.cgst + r.sgst + r.cess
        if rt == "3.1(a)":
            g3b_31a_tx += r.taxable_value
            g3b_31a_tax += tot_tax
        elif rt == "3.1(b)":
            g3b_31b_tx += r.taxable_value
        elif rt in ("3.1(c)", "3.1(e)"):
            g3b_31ce_tx += r.taxable_value
        elif rt == "3.1(d)":
            g3b_31d_tx += r.taxable_value
            g3b_31d_tax += tot_tax
        elif rt.startswith("4(A)"):
            g3b_itc_4a += tot_tax
        elif rt.startswith("4(B)"):
            g3b_itc_4b += tot_tax
        elif rt == "6.1":
            g3b_cash_paid += r.cash_paid
            g3b_itc_utilized += r.itc_utilized

    g2b_itc_total = sum((r.total_tax for r in g2b_rows), Decimal("0.00"))
    pr_itc_total = sum((r.total_tax for r in pr_rows), Decimal("0.00"))

    rule_reversals = (
        db.query(ITCRuleComputation)
        .filter(
            ITCRuleComputation.client_id == client_id,
            ITCRuleComputation.gstin_id == gstin_id,
            ITCRuleComputation.financial_year == financial_year,
        )
        .all()
    )
    computed_rule_rev = sum((c.computed_reversal_amount for c in rule_reversals), Decimal("0.00"))

    workings_spec: List[Dict[str, Any]] = [
        {
            "table_code": "Table 4 (Taxable)",
            "section_name": "Part II — Outward Supplies on which Tax is Payable",
            "description": "Taxable value of outward supplies (B2B, B2C, Exports/SEZ WPAY) + Inward RCM",
            "g1": g1_outward_taxable + g1_zero_rated,
            "g3b": g3b_31a_tx + g3b_31b_tx + g3b_31d_tx,
            "g2b": Decimal("0.00"),
            "books": Decimal("0.00"),
            "computed": g1_outward_taxable + g1_zero_rated,
            "formula": "GSTR-1 (4A+4C+5A+6A+6B+6C+7+9B) vs GSTR-3B (3.1(a)+3.1(b)+3.1(d))",
            "breakdown": {"gstr1_monthly_taxable": g1_periods, "gstr1_batches": g1_batch_ids, "gstr3b_batches": g3b_batch_ids},
        },
        {
            "table_code": "Table 5",
            "section_name": "Part II — Outward Supplies on which Tax is NOT Payable",
            "description": "Nil rated, Exempted and Non-GST outward supplies",
            "g1": g1_nil_exempt_nongst,
            "g3b": g3b_31ce_tx,
            "g2b": Decimal("0.00"),
            "books": Decimal("0.00"),
            "computed": g1_nil_exempt_nongst,
            "formula": "GSTR-1 Table 8 (Nil + Exempt + Non-GST) vs GSTR-3B Tables 3.1(c) + 3.1(e)",
            "breakdown": {"gstr1_batches": g1_batch_ids, "gstr3b_batches": g3b_batch_ids},
        },
        {
            "table_code": "Table 6",
            "section_name": "Part III — Details of ITC Availed",
            "description": "Total ITC availed as per GSTR-3B Table 4(A) vs Purchase Register Books ITC",
            "g1": Decimal("0.00"),
            "g3b": g3b_itc_4a,
            "g2b": g2b_itc_total,
            "books": pr_itc_total,
            "computed": g3b_itc_4a,
            "formula": "Sum of GSTR-3B Table 4(A)(1..5) compared against Purchase Register total tax",
            "breakdown": {"gstr3b_4A_total": str(g3b_itc_4a), "books_total": str(pr_itc_total)},
        },
        {
            "table_code": "Table 7",
            "section_name": "Part III — Details of ITC Reversed & Ineligible",
            "description": "ITC reversed in GSTR-3B Table 4(B) vs Rule 37/42/43 workings",
            "g1": Decimal("0.00"),
            "g3b": g3b_itc_4b,
            "g2b": Decimal("0.00"),
            "books": computed_rule_rev,
            "computed": g3b_itc_4b,
            "formula": "Sum of GSTR-3B Table 4(B)(1)+4(B)(2) compared against saved Rule 37/42/43 reversal workings",
            "breakdown": {"rule_computations_count": len(rule_reversals), "computed_rule_reversals": str(computed_rule_rev)},
        },
        {
            "table_code": "Table 8 (8A vs 8B/6B)",
            "section_name": "Part III — Other ITC Related Information",
            "description": "ITC as per GSTR-2B (auto-drafted) vs ITC availed in GSTR-3B Table 4(A)",
            "g1": Decimal("0.00"),
            "g3b": g3b_itc_4a,
            "g2b": g2b_itc_total,
            "books": pr_itc_total,
            "computed": g2b_itc_total - g3b_itc_4a,
            "formula": "Table 8D = Table 8A (GSTR-2B ITC) - Table 8B (GSTR-3B 4(A) ITC availed)",
            "breakdown": {"gstr2b_batches": g2b_batch_ids, "gstr3b_batches": g3b_batch_ids},
        },
        {
            "table_code": "Table 9",
            "section_name": "Part IV — Details of Tax Paid",
            "description": "Total Tax Payable (GSTR-3B 3.1 + RCM) vs Tax Paid via ITC & Cash (Table 6.1)",
            "g1": g1_outward_tax,
            "g3b": g3b_31a_tax + g3b_31d_tax,
            "g2b": Decimal("0.00"),
            "books": g3b_cash_paid + g3b_itc_utilized,
            "computed": g3b_cash_paid + g3b_itc_utilized,
            "formula": "GSTR-3B Table 6.1 (Cash Paid + ITC Utilized) compared against Tax Payable in Table 3.1",
            "breakdown": {"cash_paid": str(g3b_cash_paid), "itc_utilized": str(g3b_itc_utilized)},
        },
        {
            "table_code": "Tables 10-13",
            "section_name": "Part V — Amendments & Prior Period Spillover",
            "description": "Amendments / Credit Notes / Prior-Year Transactions reported in GSTR-1 Tables 9A/9C",
            "g1": g1_amendments_tx,
            "g3b": Decimal("0.00"),
            "g2b": Decimal("0.00"),
            "books": Decimal("0.00"),
            "computed": g1_amendments_tx,
            "formula": "GSTR-1 Tables 9A/9C (Net amendments) requiring verification for FY spillover in Tables 10/11",
            "breakdown": {"amendments_tax_impact": str(g1_amendments_tax)},
        },
    ]

    total_variance = Decimal("0.00")
    for spec in workings_spec:
        if spec["table_code"].startswith("Table 4"):
            variance = spec["g1"] - (g3b_31a_tx + g3b_31b_tx)
        elif spec["table_code"] == "Table 5":
            variance = spec["g1"] - spec["g3b"]
        elif spec["table_code"] == "Table 6":
            variance = spec["g3b"] - spec["books"]
        elif spec["table_code"] == "Table 7":
            variance = spec["g3b"] - spec["books"]
        elif spec["table_code"].startswith("Table 8"):
            variance = spec["g2b"] - spec["g3b"]
        elif spec["table_code"] == "Table 9":
            variance = spec["g3b"] - spec["books"]
        else:
            variance = Decimal("0.00")

        total_variance += abs(variance)
        db.add(
            GSTR9Working(
                run_id=run.id,
                client_id=client_id,
                gstin_id=gstin_id,
                financial_year=financial_year,
                table_code=spec["table_code"],
                section_name=spec["section_name"],
                description=spec["description"],
                gstr1_value=spec["g1"],
                gstr3b_value=spec["g3b"],
                gstr2b_value=spec["g2b"],
                books_value=spec["books"],
                computed_annual_value=spec["computed"],
                variance_amount=variance,
                calculation_formula=spec["formula"],
                source_breakdown=spec["breakdown"],
                review_status="PENDING_HUMAN_REVIEW",
            )
        )
        if abs(variance) > settings_obj.amount_tolerance and spec["table_code"] != "Table 9":
            create_exception(
                db,
                client_id=client_id,
                gstin_id=gstin_id,
                run_id=run.id,
                recon_type="GSTR9",
                financial_year=financial_year,
                tax_period="ANNUAL",
                category="MISMATCHED",
                title=f"GSTR-9 Annual Variance: {spec['table_code']}",
                reason=f"{spec['description']} shows variance of ₹{variance}. Formula: {spec['formula']}",
                taxable_diff=variance if spec["table_code"] in ("Table 4 (Taxable)", "Table 5") else Decimal("0.00"),
                tax_diff=variance if spec["table_code"] in ("Table 6", "Table 7", "Table 8 (8A vs 8B/6B)") else Decimal("0.00"),
                source_references=spec["breakdown"],
                actor_id=executed_by_id,
            )

    run.summary_metrics = {
        "periods_covered": len({tp for (_, tp) in latest_by_type_period.keys()}),
        "outward_taxable_gstr1": str(g1_outward_taxable + g1_zero_rated),
        "outward_taxable_gstr3b": str(g3b_31a_tx + g3b_31b_tx),
        "itc_2b_annual": str(g2b_itc_total),
        "itc_3b_annual": str(g3b_itc_4a),
        "itc_books_annual": str(pr_itc_total),
        "total_absolute_variance": str(total_variance),
    }
    db.commit()
    db.refresh(run)
    return run
