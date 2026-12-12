from decimal import Decimal
from typing import Dict, List

from sqlalchemy.orm import Session

from app.core.decimal_utils import ZERO, quantize_amount, to_decimal
from app.models.normalized import (
    NormalizedGstr1Record,
    NormalizedGstr2bRecord,
    NormalizedGstr3bRecord,
    NormalizedPurchaseRecord,
)
from app.models.reconciliation import Gstr9Working
from app.services.gst_validator import fy_periods


def run_gstr9_workings(
    db: Session,
    *,
    run_id: int,
    client_id: int,
    gstin_id: int,
    financial_year: str,
    rule_config: dict,
) -> List[Gstr9Working]:
    """
    Build annual GSTR-9 reconciliation workings from monthly GSTR-1, GSTR-3B, GSTR-2B, and Books data.
    Shows source & formula for every figure. Does NOT file returns or certify correctness.
    """
    rounding_cfg = rule_config.get("rounding", {})
    rounding_mode = rounding_cfg.get("mode", "ROUND_HALF_UP")
    places = int(rounding_cfg.get("decimal_places", 2))

    periods = fy_periods(financial_year)
    r1_all = (
        db.query(NormalizedGstr1Record)
        .filter(
            NormalizedGstr1Record.client_id == client_id,
            NormalizedGstr1Record.gstin_id == gstin_id,
            NormalizedGstr1Record.tax_period.in_(periods),
        )
        .all()
    )
    r3b_all = (
        db.query(NormalizedGstr3bRecord)
        .filter(
            NormalizedGstr3bRecord.client_id == client_id,
            NormalizedGstr3bRecord.gstin_id == gstin_id,
            NormalizedGstr3bRecord.tax_period.in_(periods),
        )
        .all()
    )
    r2b_all = (
        db.query(NormalizedGstr2bRecord)
        .filter(
            NormalizedGstr2bRecord.client_id == client_id,
            NormalizedGstr2bRecord.gstin_id == gstin_id,
            NormalizedGstr2bRecord.tax_period.in_(periods),
        )
        .all()
    )
    pr_all = (
        db.query(NormalizedPurchaseRecord)
        .filter(
            NormalizedPurchaseRecord.client_id == client_id,
            NormalizedPurchaseRecord.gstin_id == gstin_id,
            NormalizedPurchaseRecord.tax_period.in_(periods),
        )
        .all()
    )

    def q(v: Decimal) -> Decimal:
        return quantize_amount(v, places, rounding_mode)

    def sum_records(records) -> Dict[str, Decimal]:
        return {
            "taxable": q(sum((to_decimal(r.taxable_value) for r in records), ZERO)),
            "igst": q(sum((to_decimal(r.igst) for r in records), ZERO)),
            "cgst": q(sum((to_decimal(r.cgst) for r in records), ZERO)),
            "sgst": q(sum((to_decimal(r.sgst) for r in records), ZERO)),
            "cess": q(sum((to_decimal(r.cess) for r in records), ZERO)),
        }

    # Separate current-FY vs previous-FY amendments reported in this FY
    def is_prior_fy_amendment(rec) -> bool:
        if not rec.is_amendment or not rec.original_period:
            return False
        return rec.original_period not in periods

    r1_cur_taxable = [r for r in r1_all if r.section_type in ("B2B", "B2CL", "B2CS", "EXP", "CDNR", "CDNUR", "B2BA", "CDNRA", "EXPA") and not r.reverse_charge and not is_prior_fy_amendment(r)]
    r1_non_tax = [r for r in r1_all if r.section_type in ("NIL_EXEMPT", "NON_GST", "RCM") or r.reverse_charge]
    r1_prev_fy_adj = [r for r in r1_all if is_prior_fy_amendment(r)]

    t4 = sum_records(r1_cur_taxable)
    t5 = sum_records(r1_non_tax)
    t10_13 = sum_records(r1_prev_fy_adj)

    r3b_outward = [r for r in r3b_all if r.table_code in ("3.1(a)", "3.1(b)")]
    t9_tax = sum_records(r3b_outward)

    r3b_itc_4a = [r for r in r3b_all if r.table_code.startswith("4(A)")]
    r3b_itc_4b = [r for r in r3b_all if r.table_code.startswith("4(B)")]
    t6 = sum_records(r3b_itc_4a)
    t7 = sum_records(r3b_itc_4b)

    r2b_elig = [r for r in r2b_all if r.itc_availability == "Y"]
    t8_2b = sum_records(r2b_elig)
    t8_net_3b_itc = {
        "taxable": ZERO,
        "igst": q(t6["igst"] - t7["igst"]),
        "cgst": q(t6["cgst"] - t7["cgst"]),
        "sgst": q(t6["sgst"] - t7["sgst"]),
        "cess": q(t6["cess"] - t7["cess"]),
    }

    pr_elig = [r for r in pr_all if r.itc_eligibility_books == "ELIGIBLE"]
    pr_sum = sum_records(pr_elig)

    pr_inputs = sum_records([r for r in pr_elig if r.supply_category == "INPUT"])
    pr_cap_goods = sum_records([r for r in pr_elig if r.supply_category == "CAPITAL_GOODS"])
    pr_services = sum_records([r for r in pr_elig if r.supply_category == "INPUT_SERVICE"])

    periods_present = sorted({r.tax_period for r in (r1_all + r3b_all + r2b_all + pr_all)})

    rows: List[Gstr9Working] = []

    def add_row(
        table: str,
        desc: str,
        group: str,
        vals: Dict[str, Decimal],
        books_val: Decimal,
        variance: Decimal,
        formula: str,
        breakdown: dict,
    ) -> None:
        w = Gstr9Working(
            run_id=run_id,
            client_id=client_id,
            gstin_id=gstin_id,
            financial_year=financial_year,
            gstr9_table=table,
            description=desc,
            section_group=group,
            taxable_value=vals["taxable"],
            igst=vals["igst"],
            cgst=vals["cgst"],
            sgst=vals["sgst"],
            cess=vals["cess"],
            books_value=q(books_val),
            variance=q(variance),
            formula_explanation=formula,
            source_breakdown_json=breakdown,
        )
        db.add(w)
        rows.append(w)

    add_row(
        "Table 4",
        "Advances, inward & outward supplies made during FY on which tax is payable",
        "OUTWARD",
        t4,
        t9_tax["taxable"],
        t4["taxable"] - t9_tax["taxable"],
        "SUM(GSTR-1 B2B + B2CL + B2CS + EXP + CDNR + Current-FY Amendments excl. RCM) vs GSTR-3B 3.1(a)+3.1(b)",
        {"periods_included": periods_present, "gstr1_record_count": len(r1_cur_taxable), "comparison_target": "GSTR-3B 3.1(a)+(b) taxable"},
    )
    add_row(
        "Table 5",
        "Outward supplies made during FY on which tax is not payable (Nil/Exempt/Non-GST/Outward RCM)",
        "OUTWARD",
        t5,
        sum_records([r for r in r3b_all if r.table_code in ("3.1(c)", "3.1(e)")])["taxable"],
        t5["taxable"] - sum_records([r for r in r3b_all if r.table_code in ("3.1(c)", "3.1(e)")])["taxable"],
        "SUM(GSTR-1 Table 8 Nil/Exempt/Non-GST + Outward RCM 4B) vs GSTR-3B 3.1(c)+3.1(e)",
        {"periods_included": periods_present, "record_count": len(r1_non_tax)},
    )
    add_row(
        "Table 6",
        "Details of ITC availed during the financial year (GSTR-3B 4(A) vs Books classification)",
        "ITC",
        t6,
        pr_sum["igst"] + pr_sum["cgst"] + pr_sum["sgst"] + pr_sum["cess"],
        (t6["igst"] + t6["cgst"] + t6["sgst"] + t6["cess"]) - (pr_sum["igst"] + pr_sum["cgst"] + pr_sum["sgst"] + pr_sum["cess"]),
        "SUM(GSTR-3B Table 4(A)(1..5)) compared with Eligible Purchase Register ITC (Inputs/Capital Goods/Input Services)",
        {
            "books_inputs_tax": str(pr_inputs["igst"] + pr_inputs["cgst"] + pr_inputs["sgst"]),
            "books_capital_goods_tax": str(pr_cap_goods["igst"] + pr_cap_goods["cgst"] + pr_cap_goods["sgst"]),
            "books_input_services_tax": str(pr_services["igst"] + pr_services["cgst"] + pr_services["sgst"]),
        },
    )
    add_row(
        "Table 7",
        "Details of ITC reversed and Ineligible ITC for the financial year (GSTR-3B Table 4(B))",
        "ITC",
        t7,
        ZERO,
        t7["igst"] + t7["cgst"] + t7["sgst"] + t7["cess"],
        "SUM(GSTR-3B Table 4(B)(1) Rule 38/42/43/17(5) + 4(B)(2) Others)",
        {"periods_included": periods_present},
    )
    add_row(
        "Table 8",
        "Other ITC related information: GSTR-2B Eligible ITC vs Net ITC availed in GSTR-3B (4A - 4B)",
        "ITC",
        t8_2b,
        t8_net_3b_itc["igst"] + t8_net_3b_itc["cgst"] + t8_net_3b_itc["sgst"] + t8_net_3b_itc["cess"],
        (t8_2b["igst"] + t8_2b["cgst"] + t8_2b["sgst"] + t8_2b["cess"]) - (t8_net_3b_itc["igst"] + t8_net_3b_itc["cgst"] + t8_net_3b_itc["sgst"] + t8_net_3b_itc["cess"]),
        "SUM(GSTR-2B Eligible ITC) minus Net ITC in GSTR-3B (Table 6 - Table 7)",
        {"gstr2b_eligible_count": len(r2b_elig)},
    )
    add_row(
        "Table 9",
        "Details of tax payable / declared in GSTR-3B returns filed during the FY",
        "TAX_PAID",
        t9_tax,
        t4["igst"] + t4["cgst"] + t4["sgst"] + t4["cess"],
        (t9_tax["igst"] + t9_tax["cgst"] + t9_tax["sgst"] + t9_tax["cess"]) - (t4["igst"] + t4["cgst"] + t4["sgst"] + t4["cess"]),
        "SUM(GSTR-3B 3.1(a)+3.1(b) Tax) vs GSTR-1 Table 4 Total Tax",
        {"note": "Reflects return liability from uploaded GSTR-3B; actual cash/ITC ledger set-off requires Electronic Liability Ledger."},
    )
    add_row(
        "Tables 10-13",
        "Prior-FY Amendments / Credit-Debit Notes reported in current FY returns",
        "PREV_YEAR_ADJ",
        t10_13,
        ZERO,
        t10_13["taxable"],
        "SUM(GSTR-1 Amendments/CDNs whose original_period falls outside selected FY)",
        {"prior_fy_record_count": len(r1_prev_fy_adj), "disclaimer": "Working aid only — does not file GSTR-9 or certify correctness."},
    )

    db.flush()
    return rows
