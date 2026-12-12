from collections import defaultdict
from decimal import Decimal
from typing import Dict, List

from sqlalchemy.orm import Session

from app.core.decimal_utils import ZERO, pct_difference, quantize_amount, to_decimal, within_tolerance
from app.models.normalized import NormalizedGstr1Record, NormalizedGstr3bRecord
from app.models.reconciliation import Gstr1Vs3bResult


def run_gstr1_vs_3b_reconciliation(
    db: Session,
    *,
    run_id: int,
    client_id: int,
    gstin_id: int,
    tax_period: str,
    rule_config: dict,
    gstr1_file_ids: List[int],
    gstr3b_file_ids: List[int],
) -> List[Gstr1Vs3bResult]:
    """
    Table-wise summary reconciliation between GSTR-1 and GSTR-3B.
    Note: GSTR-3B is a summary return; invoice-level matching against 3B is never claimed.
    Amendments (is_amendment=True) are isolated from current-period fresh supplies and
    deduplicated against same-period originals to prevent double counting.
    """
    rounding_cfg = rule_config.get("rounding", {})
    rounding_mode = rounding_cfg.get("mode", "ROUND_HALF_UP")
    places = int(rounding_cfg.get("decimal_places", 2))

    tol_cfg = rule_config.get("matching_tolerances", {})
    taxable_tol = to_decimal(tol_cfg.get("taxable_abs_tolerance", "1.00"))
    tax_tol = to_decimal(tol_cfg.get("tax_abs_tolerance", "1.00"))
    pct_tol = to_decimal(tol_cfg.get("pct_tolerance", "0.50"))

    r1_records = (
        db.query(NormalizedGstr1Record)
        .filter(
            NormalizedGstr1Record.client_id == client_id,
            NormalizedGstr1Record.gstin_id == gstin_id,
            NormalizedGstr1Record.tax_period == tax_period,
            NormalizedGstr1Record.uploaded_file_id.in_(gstr1_file_ids) if gstr1_file_ids else True,
        )
        .all()
    )
    r3b_records = (
        db.query(NormalizedGstr3bRecord)
        .filter(
            NormalizedGstr3bRecord.client_id == client_id,
            NormalizedGstr3bRecord.gstin_id == gstin_id,
            NormalizedGstr3bRecord.tax_period == tax_period,
            NormalizedGstr3bRecord.uploaded_file_id.in_(gstr3b_file_ids) if gstr3b_file_ids else True,
        )
        .all()
    )

    # Index same-period original invoice numbers so an amendment in the same period doesn't double-count
    same_period_originals = {
        (rec.counterparty_gstin or "", rec.invoice_number_norm or "")
        for rec in r1_records
        if not rec.is_amendment and rec.invoice_number_norm
    }

    r3b_by_table: Dict[str, Dict[str, Decimal]] = defaultdict(
        lambda: {"taxable": ZERO, "igst": ZERO, "cgst": ZERO, "sgst": ZERO, "cess": ZERO, "refs": []}  # type: ignore[dict-item]
    )
    for rec in r3b_records:
        bucket = r3b_by_table[rec.table_code]
        bucket["taxable"] += to_decimal(rec.taxable_value)
        bucket["igst"] += to_decimal(rec.igst)
        bucket["cgst"] += to_decimal(rec.cgst)
        bucket["sgst"] += to_decimal(rec.sgst)
        bucket["cess"] += to_decimal(rec.cess)
        bucket["refs"].append(rec.source_ref_json)

    mappings = rule_config.get("gstr1_to_3b_mappings", [])
    results: List[Gstr1Vs3bResult] = []

    for mp in mappings:
        sections = set(mp.get("gstr1_sections", []))
        exclude_rcm = bool(mp.get("exclude_reverse_charge", False))
        info_only = bool(mp.get("informational_only", False))
        g3b_table = mp.get("gstr3b_table", "")

        cur_tx = cur_i = cur_c = cur_s = cur_cs = ZERO
        amd_tx = amd_i = amd_c = amd_s = amd_cs = ZERO
        src_refs_1 = []
        amendment_notes = []

        for rec in r1_records:
            if rec.section_type not in sections:
                continue
            if exclude_rcm and rec.reverse_charge:
                continue

            if rec.is_amendment:
                # If the original invoice is ALSO present in this same period's non-amendment rows,
                # skip double counting the base and warn; otherwise amendment carries net delta in current period.
                orig_key = (rec.counterparty_gstin or "", rec.original_invoice_no or "")
                if rec.original_invoice_no and orig_key in same_period_originals and (not rec.original_period or rec.original_period == tax_period):
                    amendment_notes.append(
                        f"Amendment {rec.invoice_number} (orig {rec.original_invoice_no}) excluded from additive sum to prevent same-period double counting."
                    )
                    continue
                amd_tx += to_decimal(rec.taxable_value)
                amd_i += to_decimal(rec.igst)
                amd_c += to_decimal(rec.cgst)
                amd_s += to_decimal(rec.sgst)
                amd_cs += to_decimal(rec.cess)
                amendment_notes.append(
                    f"Amendment {rec.invoice_number} (orig period {rec.original_period or 'prior'}): taxable {quantize_amount(rec.taxable_value, places, rounding_mode)}"
                )
            else:
                cur_tx += to_decimal(rec.taxable_value)
                cur_i += to_decimal(rec.igst)
                cur_c += to_decimal(rec.cgst)
                cur_s += to_decimal(rec.sgst)
                cur_cs += to_decimal(rec.cess)

            src_refs_1.append(rec.source_ref_json)

        g1_tx = quantize_amount(cur_tx + amd_tx, places, rounding_mode)
        g1_i = quantize_amount(cur_i + amd_i, places, rounding_mode)
        g1_c = quantize_amount(cur_c + amd_c, places, rounding_mode)
        g1_s = quantize_amount(cur_s + amd_s, places, rounding_mode)
        g1_cs = quantize_amount(cur_cs + amd_cs, places, rounding_mode)

        b3 = r3b_by_table.get(g3b_table, {})
        g3_tx = quantize_amount(b3.get("taxable", ZERO), places, rounding_mode)
        g3_i = quantize_amount(b3.get("igst", ZERO), places, rounding_mode)
        g3_c = quantize_amount(b3.get("cgst", ZERO), places, rounding_mode)
        g3_s = quantize_amount(b3.get("sgst", ZERO), places, rounding_mode)
        g3_cs = quantize_amount(b3.get("cess", ZERO), places, rounding_mode)

        d_tx = quantize_amount(g1_tx - g3_tx, places, rounding_mode)
        d_i = quantize_amount(g1_i - g3_i, places, rounding_mode)
        d_c = quantize_amount(g1_c - g3_c, places, rounding_mode)
        d_s = quantize_amount(g1_s - g3_s, places, rounding_mode)
        d_cs = quantize_amount(g1_cs - g3_cs, places, rounding_mode)

        g1_total_tax = g1_i + g1_c + g1_s + g1_cs
        g3_total_tax = g3_i + g3_c + g3_s + g3_cs

        pct_tx = pct_difference(g1_tx, g3_tx)
        pct_tax = pct_difference(g1_total_tax, g3_total_tax)

        if info_only:
            status = "INFO_ONLY"
            explanation = (
                "Informational disclosure only: GSTR-1 Table 4B reflects outward supplies where recipient pays RCM, "
                "whereas GSTR-3B Table 3.1(d) reflects inward supplies liable to RCM paid by this taxpayer. "
                "These tables are not 1:1 comparable."
            )
        elif d_tx == ZERO and d_i == ZERO and d_c == ZERO and d_s == ZERO and d_cs == ZERO:
            status = "MATCHED"
            explanation = f"GSTR-1 ({mp['gstr1_tables_display']}) exactly matches GSTR-3B Table {g3b_table} (summary-level comparison)."
        elif (
            within_tolerance(g1_tx, g3_tx, taxable_tol, pct_tol)
            and within_tolerance(g1_i, g3_i, tax_tol, pct_tol)
            and within_tolerance(g1_c, g3_c, tax_tol, pct_tol)
            and within_tolerance(g1_s, g3_s, tax_tol, pct_tol)
            and within_tolerance(g1_cs, g3_cs, tax_tol, pct_tol)
        ):
            status = "TOLERANCE_MATCH"
            explanation = (
                f"Difference between GSTR-1 and GSTR-3B Table {g3b_table} is within configured rounding/tolerance "
                f"(Taxable diff: {d_tx}, Total Tax diff: {g1_total_tax - g3_total_tax})."
            )
        else:
            status = "MISMATCHED"
            direction = "excess in GSTR-1 over GSTR-3B" if (d_tx > ZERO or (g1_total_tax - g3_total_tax) > ZERO) else "short-reporting in GSTR-1 vs GSTR-3B"
            explanation = (
                f"Summary-level variance detected ({direction}) between GSTR-1 ({mp['gstr1_tables_display']}) "
                f"and GSTR-3B Table {g3b_table}. Taxable diff: {d_tx} ({pct_tx}%), "
                f"Tax diffs [IGST: {d_i}, CGST: {d_c}, SGST: {d_s}, Cess: {d_cs}]."
            )

        if amendment_notes:
            explanation += " | Period separation: " + "; ".join(amendment_notes[:5])

        res = Gstr1Vs3bResult(
            run_id=run_id,
            client_id=client_id,
            gstin_id=gstin_id,
            tax_period=tax_period,
            comparison_key=mp["key"],
            category_label=mp["label"],
            gstr1_tables=mp["gstr1_tables_display"],
            gstr3b_table=g3b_table,
            gstr1_taxable=g1_tx,
            gstr1_igst=g1_i,
            gstr1_cgst=g1_c,
            gstr1_sgst=g1_s,
            gstr1_cess=g1_cs,
            gstr3b_taxable=g3_tx,
            gstr3b_igst=g3_i,
            gstr3b_cgst=g3_c,
            gstr3b_sgst=g3_s,
            gstr3b_cess=g3_cs,
            diff_taxable=d_tx,
            diff_igst=d_i,
            diff_cgst=d_c,
            diff_sgst=d_s,
            diff_cess=d_cs,
            pct_diff_taxable=pct_tx,
            pct_diff_total_tax=pct_tax,
            amendment_impact_taxable=quantize_amount(amd_tx, places, rounding_mode),
            status=status,
            explanation=explanation,
            source_refs_json={
                "note": "GSTR-3B is a summary return; comparison is strictly at table summary level.",
                "current_period_gstr1_taxable": str(quantize_amount(cur_tx, places, rounding_mode)),
                "amendment_period_gstr1_taxable": str(quantize_amount(amd_tx, places, rounding_mode)),
                "gstr1_refs_count": len(src_refs_1),
                "gstr1_sample_refs": src_refs_1[:10],
                "gstr3b_refs": b3.get("refs", []),
            },
        )
        db.add(res)
        results.append(res)

    db.flush()
    return results
