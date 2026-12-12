from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.decimal_utils import HUNDRED, ZERO, quantize_amount, to_decimal
from app.models.normalized import NormalizedGstr2bRecord, NormalizedGstr3bRecord, NormalizedPurchaseRecord
from app.models.reconciliation import ItcReconciliationItem
from app.services.gst_validator import period_end_date


def run_itc_reconciliation(
    db: Session,
    *,
    run_id: int,
    client_id: int,
    gstin_id: int,
    tax_period: str,
    rule_config: dict,
    gstr2b_file_ids: List[int],
    pr_file_ids: List[int],
    gstr3b_file_ids: List[int],
    itc_params: Optional[dict] = None,
) -> List[ItcReconciliationItem]:
    """
    Reconcile ITC available in GSTR-2B vs ITC recorded in Purchase Register vs ITC claimed/reversed in GSTR-3B.
    Supports Eligible, Ineligible, Blocked, Reversed, Reclaimed, Pending Review, plus Rule 37, Rule 42 & Rule 43 workings.
    Legal eligibility is never auto-determined solely from invoice presence; human review is flagged.
    """
    rounding_cfg = rule_config.get("rounding", {})
    rounding_mode = rounding_cfg.get("mode", "ROUND_HALF_UP")
    places = int(rounding_cfg.get("decimal_places", 2))
    itc_rules = rule_config.get("itc_rules", {})
    rule37_days = int(itc_rules.get("rule37_payment_days", 180))
    rule42_d2_pct = to_decimal(itc_rules.get("rule42_d2_common_credit_pct", "5.00"))
    rule43_months = int(itc_rules.get("rule43_capital_goods_useful_life_months", 60))

    params = itc_params or {}
    as_of = period_end_date(tax_period)

    recs_2b = (
        db.query(NormalizedGstr2bRecord)
        .filter(
            NormalizedGstr2bRecord.client_id == client_id,
            NormalizedGstr2bRecord.gstin_id == gstin_id,
            NormalizedGstr2bRecord.tax_period == tax_period,
            NormalizedGstr2bRecord.uploaded_file_id.in_(gstr2b_file_ids) if gstr2b_file_ids else True,
        )
        .all()
    )
    recs_pr = (
        db.query(NormalizedPurchaseRecord)
        .filter(
            NormalizedPurchaseRecord.client_id == client_id,
            NormalizedPurchaseRecord.gstin_id == gstin_id,
            NormalizedPurchaseRecord.tax_period == tax_period,
            NormalizedPurchaseRecord.uploaded_file_id.in_(pr_file_ids) if pr_file_ids else True,
        )
        .all()
    )
    recs_3b = (
        db.query(NormalizedGstr3bRecord)
        .filter(
            NormalizedGstr3bRecord.client_id == client_id,
            NormalizedGstr3bRecord.gstin_id == gstin_id,
            NormalizedGstr3bRecord.tax_period == tax_period,
            NormalizedGstr3bRecord.uploaded_file_id.in_(gstr3b_file_ids) if gstr3b_file_ids else True,
        )
        .all()
    )

    def sum_tax(items) -> Dict[str, Decimal]:
        return {
            "igst": quantize_amount(sum((to_decimal(x.igst) for x in items), ZERO), places, rounding_mode),
            "cgst": quantize_amount(sum((to_decimal(x.cgst) for x in items), ZERO), places, rounding_mode),
            "sgst": quantize_amount(sum((to_decimal(x.sgst) for x in items), ZERO), places, rounding_mode),
            "cess": quantize_amount(sum((to_decimal(x.cess) for x in items), ZERO), places, rounding_mode),
        }

    r2b_elig = sum_tax([r for r in recs_2b if r.itc_availability == "Y"])
    r2b_inelig = sum_tax([r for r in recs_2b if r.itc_availability != "Y"])

    pr_elig = sum_tax([r for r in recs_pr if r.itc_eligibility_books == "ELIGIBLE"])
    pr_inelig = sum_tax([r for r in recs_pr if r.itc_eligibility_books == "INELIGIBLE"])
    pr_blocked = sum_tax([r for r in recs_pr if r.itc_eligibility_books == "BLOCKED"])
    pr_pending = sum_tax([r for r in recs_pr if r.itc_eligibility_books == "PENDING"])

    r3b_4a = sum_tax([r for r in recs_3b if r.table_code.startswith("4(A)")])
    r3b_4b = sum_tax([r for r in recs_3b if r.table_code.startswith("4(B)")])
    r3b_4d = sum_tax([r for r in recs_3b if r.table_code.startswith("4(D)")])

    items: List[ItcReconciliationItem] = []

    def add_item(
        *,
        particulars: str,
        classification: str,
        b2: Dict[str, Decimal],
        bk: Dict[str, Decimal],
        b3: Dict[str, Decimal],
        rule_ref: str,
        calc: dict,
        human_review: bool = True,
        refs: Optional[dict] = None,
    ) -> None:
        # Variance compares 2B vs 3B if 2B present else Books vs 3B
        vi = quantize_amount(b2["igst"] - b3["igst"], places, rounding_mode)
        vc = quantize_amount(b2["cgst"] - b3["cgst"], places, rounding_mode)
        vs = quantize_amount(b2["sgst"] - b3["sgst"], places, rounding_mode)
        vcs = quantize_amount(b2["cess"] - b3["cess"], places, rounding_mode)
        row = ItcReconciliationItem(
            run_id=run_id,
            client_id=client_id,
            gstin_id=gstin_id,
            tax_period=tax_period,
            particulars=particulars,
            classification=classification,
            itc_2b_igst=b2["igst"],
            itc_2b_cgst=b2["cgst"],
            itc_2b_sgst=b2["sgst"],
            itc_2b_cess=b2["cess"],
            itc_books_igst=bk["igst"],
            itc_books_cgst=bk["cgst"],
            itc_books_sgst=bk["sgst"],
            itc_books_cess=bk["cess"],
            itc_3b_igst=b3["igst"],
            itc_3b_cgst=b3["cgst"],
            itc_3b_sgst=b3["sgst"],
            itc_3b_cess=b3["cess"],
            variance_igst=vi,
            variance_cgst=vc,
            variance_sgst=vs,
            variance_cess=vcs,
            rule_reference=rule_ref,
            calculation_json=calc,
            human_review_required=human_review,
            review_status="PENDING_REVIEW",
            source_refs_json=refs or {},
        )
        db.add(row)
        items.append(row)

    zero_map = {"igst": ZERO, "cgst": ZERO, "sgst": ZERO, "cess": ZERO}

    # 1. Eligible ITC comparison (2B Eligible vs Books Eligible vs 3B 4(A))
    add_item(
        particulars="Eligible ITC Available (GSTR-2B 'Y' vs Books Eligible vs GSTR-3B Table 4(A))",
        classification="ELIGIBLE",
        b2=r2b_elig,
        bk=pr_elig,
        b3=r3b_4a,
        rule_ref="Sec 16(2)(aa) & Rule 36(4) — Subject to CA legal eligibility verification",
        calc={"note": "Variance = GSTR-2B Eligible - GSTR-3B 4(A) claimed; Books vs 3B tracked alongside."},
        human_review=True,
        refs={"gstr2b_count": len(recs_2b), "pr_count": len(recs_pr)},
    )

    # 2. Ineligible ITC (2B 'N' vs Books Ineligible vs 3B 4(D)(2))
    add_item(
        particulars="Ineligible ITC (GSTR-2B 'N' / Sec 16(4) / POS Restricted)",
        classification="INELIGIBLE",
        b2=r2b_inelig,
        bk=pr_inelig,
        b3=r3b_4d,
        rule_ref="Sec 16(4) / Place of Supply / GSTR-2B Ineligible flag",
        calc={"note": "Requires verification that ineligible 2B credit was not claimed in GSTR-3B Table 4(A)."},
    )

    # 3. Blocked Credit Sec 17(5)
    add_item(
        particulars="Blocked Credit (Books tagged BLOCKED — Sec 17(5) Review)",
        classification="BLOCKED",
        b2=zero_map,
        bk=pr_blocked,
        b3=zero_map,
        rule_ref=itc_rules.get("blocked_credit_section_ref", "Section 17(5) CGST Act"),
        calc={"note": "Blocked credits cannot be auto-inferred solely from invoice presence; verify vendor/HSN classification."},
    )

    # 4. Pending Review in Books
    add_item(
        particulars="Pending Review ITC (Books tagged PENDING / Unclassified)",
        classification="PENDING_REVIEW",
        b2=zero_map,
        bk=pr_pending,
        b3=zero_map,
        rule_ref="Pending CA & Audit Team Eligibility Classification",
        calc={"count": len([r for r in recs_pr if r.itc_eligibility_books == "PENDING"])},
    )

    # 5. Reversed ITC (GSTR-3B 4(B))
    add_item(
        particulars="ITC Reversed in GSTR-3B Table 4(B)",
        classification="REVERSED",
        b2=zero_map,
        bk=zero_map,
        b3=r3b_4b,
        rule_ref="GSTR-3B Table 4(B)(1) & 4(B)(2)",
        calc={"note": "Includes Rules 38/42/43 & other reversals reported in GSTR-3B."},
    )

    # 6. Reclaimed ITC (user-supplied or 4(D)(1))
    reclaimed_amt = {
        "igst": quantize_amount(params.get("reclaimed_igst", 0), places, rounding_mode),
        "cgst": quantize_amount(params.get("reclaimed_cgst", 0), places, rounding_mode),
        "sgst": quantize_amount(params.get("reclaimed_sgst", 0), places, rounding_mode),
        "cess": quantize_amount(params.get("reclaimed_cess", 0), places, rounding_mode),
    }
    add_item(
        particulars="Reclaimed ITC (Previously Reversed under Rule 37 / Sec 16(2)(b))",
        classification="RECLAIMED",
        b2=zero_map,
        bk=reclaimed_amt,
        b3=reclaimed_amt,
        rule_ref="Rule 37(4) & GSTR-3B Table 4(D)(1)",
        calc={"input_reclaimed": {k: str(v) for k, v in reclaimed_amt.items()}},
    )

    # 7. Rule 37 Working (180-day non-payment reversal check)
    overdue_pr = [
        r for r in recs_pr
        if r.payment_status != "PAID"
        and r.invoice_date is not None
        and (as_of - r.invoice_date).days > rule37_days
        and not r.is_rcm
    ]
    r37_sum = sum_tax(overdue_pr)
    add_item(
        particulars=f"Rule 37 Working: Unpaid Invoices > {rule37_days} Days as of {as_of.isoformat()}",
        classification="RULE_37",
        b2=zero_map,
        bk=r37_sum,
        b3=zero_map,
        rule_ref=f"Section 16(2) Second Proviso & Rule 37 (Threshold: {rule37_days} days)",
        calc={
            "threshold_days": rule37_days,
            "as_of_date": as_of.isoformat(),
            "overdue_invoice_count": len(overdue_pr),
            "overdue_invoices": [
                {
                    "invoice_number": r.invoice_number,
                    "supplier_gstin": r.supplier_gstin,
                    "invoice_date": r.invoice_date.isoformat() if r.invoice_date else None,
                    "days_unpaid": (as_of - r.invoice_date).days if r.invoice_date else None,
                    "total_tax": str(to_decimal(r.igst) + to_decimal(r.cgst) + to_decimal(r.sgst) + to_decimal(r.cess)),
                }
                for r in overdue_pr[:25]
            ],
        },
    )

    # 8. Rule 42 Working (Common Credit Reversal for Inputs & Input Services)
    total_tax_books = (
        pr_elig["igst"] + pr_elig["cgst"] + pr_elig["sgst"] + pr_elig["cess"]
        + pr_inelig["igst"] + pr_inelig["cgst"] + pr_inelig["sgst"] + pr_inelig["cess"]
    )
    T = to_decimal(params.get("rule42_T", total_tax_books))
    T1 = to_decimal(params.get("rule42_T1", ZERO))  # Non-business use
    T2 = to_decimal(params.get("rule42_T2", ZERO))  # Exempt supplies exclusively
    T3 = to_decimal(params.get("rule42_T3", pr_blocked["igst"] + pr_blocked["cgst"] + pr_blocked["sgst"] + pr_blocked["cess"]))
    T4 = to_decimal(params.get("rule42_T4", ZERO))  # Taxable supplies exclusively
    E = to_decimal(params.get("exempt_turnover", ZERO))
    F = to_decimal(params.get("total_turnover", ZERO))

    C1 = max(ZERO, T - (T1 + T2 + T3))
    C2 = max(ZERO, C1 - T4)
    D1 = quantize_amount((E / F) * C2, places, rounding_mode) if F > ZERO else ZERO
    D2 = quantize_amount((rule42_d2_pct / HUNDRED) * C2, places, rounding_mode) if E > ZERO else ZERO
    C3 = quantize_amount(max(ZERO, C2 - (D1 + D2)), places, rounding_mode)
    r42_rev_total = quantize_amount(D1 + D2, places, rounding_mode)

    add_item(
        particulars="Rule 42 Working: Common Input/Input Service Credit Reversal (D1 + D2)",
        classification="RULE_42",
        b2=zero_map,
        bk={"igst": r42_rev_total, "cgst": ZERO, "sgst": ZERO, "cess": ZERO},
        b3=r3b_4b,
        rule_ref="CGST Rule 42 (Inputs & Input Services Apportionment)",
        calc={
            "T_total_itc": str(quantize_amount(T, places, rounding_mode)),
            "T1_non_business": str(quantize_amount(T1, places, rounding_mode)),
            "T2_exclusively_exempt": str(quantize_amount(T2, places, rounding_mode)),
            "T3_blocked_sec17_5": str(quantize_amount(T3, places, rounding_mode)),
            "C1_net_itc": str(quantize_amount(C1, places, rounding_mode)),
            "T4_exclusively_taxable": str(quantize_amount(T4, places, rounding_mode)),
            "C2_common_credit": str(quantize_amount(C2, places, rounding_mode)),
            "E_exempt_turnover": str(quantize_amount(E, places, rounding_mode)),
            "F_total_turnover": str(quantize_amount(F, places, rounding_mode)),
            "D1_exempt_reversal": str(D1),
            "D2_non_business_pct": str(rule42_d2_pct),
            "D2_non_business_reversal": str(D2),
            "C3_eligible_common_credit": str(C3),
            "total_reversal_D1_plus_D2": str(r42_rev_total),
        },
    )

    # 9. Rule 43 Working (Capital Goods Common Credit Reversal)
    cg_records = [r for r in recs_pr if r.supply_category == "CAPITAL_GOODS"]
    cg_default_tax = sum((to_decimal(r.igst) + to_decimal(r.cgst) + to_decimal(r.sgst) + to_decimal(r.cess) for r in cg_records), ZERO)
    Tc = to_decimal(params.get("rule43_Tc", cg_default_tax))
    Tm = quantize_amount(Tc / Decimal(rule43_months), places, rounding_mode) if rule43_months > 0 else ZERO
    Te = quantize_amount((E / F) * Tm, places, rounding_mode) if F > ZERO else ZERO

    add_item(
        particulars=f"Rule 43 Working: Capital Goods Monthly Reversal (Te over {rule43_months} months)",
        classification="RULE_43",
        b2=zero_map,
        bk={"igst": Te, "cgst": ZERO, "sgst": ZERO, "cess": ZERO},
        b3=zero_map,
        rule_ref=f"CGST Rule 43 (Useful life: {rule43_months} months)",
        calc={
            "Tc_common_capital_goods_itc": str(quantize_amount(Tc, places, rounding_mode)),
            "useful_life_months": rule43_months,
            "Tm_monthly_common_credit": str(Tm),
            "E_exempt_turnover": str(quantize_amount(E, places, rounding_mode)),
            "F_total_turnover": str(quantize_amount(F, places, rounding_mode)),
            "Te_monthly_reversal_required": str(Te),
            "capital_goods_invoices_count": len(cg_records),
        },
    )

    db.flush()
    return items
