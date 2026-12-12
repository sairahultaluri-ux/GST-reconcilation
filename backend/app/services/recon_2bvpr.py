from decimal import Decimal
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.core.decimal_utils import ZERO, quantize_amount, to_decimal, within_tolerance
from app.models.normalized import NormalizedGstr2bRecord, NormalizedPurchaseRecord
from app.models.reconciliation import Gstr2bVsPrMatch


def _tax_components_match(
    r2b: NormalizedGstr2bRecord,
    rpr: NormalizedPurchaseRecord,
    taxable_tol: Decimal,
    tax_tol: Decimal,
    pct_tol: Decimal,
) -> Tuple[bool, bool, bool]:
    """
    Returns (exact_all, within_tol_all, taxable_ok_tax_diff).
    """
    d_tx = abs(to_decimal(r2b.taxable_value) - to_decimal(rpr.taxable_value))
    d_i = abs(to_decimal(r2b.igst) - to_decimal(rpr.igst))
    d_c = abs(to_decimal(r2b.cgst) - to_decimal(rpr.cgst))
    d_s = abs(to_decimal(r2b.sgst) - to_decimal(rpr.sgst))
    d_cs = abs(to_decimal(r2b.cess) - to_decimal(rpr.cess))

    exact = d_tx <= Decimal("0.01") and d_i <= Decimal("0.01") and d_c <= Decimal("0.01") and d_s <= Decimal("0.01") and d_cs <= Decimal("0.01")
    tol_ok = (
        within_tolerance(r2b.taxable_value, rpr.taxable_value, taxable_tol, pct_tol)
        and within_tolerance(r2b.igst, rpr.igst, tax_tol, pct_tol)
        and within_tolerance(r2b.cgst, rpr.cgst, tax_tol, pct_tol)
        and within_tolerance(r2b.sgst, rpr.sgst, tax_tol, pct_tol)
        and within_tolerance(r2b.cess, rpr.cess, tax_tol, pct_tol)
    )
    taxable_ok = within_tolerance(r2b.taxable_value, rpr.taxable_value, taxable_tol, pct_tol)
    return exact, tol_ok, taxable_ok


def _doc_type_2b(rec: NormalizedGstr2bRecord) -> str:
    if rec.section_type in ("IMPG", "IMPGA") or rec.note_type == "IMPG":
        return "IMPG"
    if rec.note_type == "C":
        return "CR"
    if rec.note_type == "D":
        return "DR"
    return "INV"


def _date_diff_days(d1, d2) -> int:
    if d1 is None or d2 is None:
        return 0
    return abs((d1 - d2).days)


def _create_match_row(
    *,
    run_id: int,
    client_id: int,
    gstin_id: int,
    tax_period: str,
    r2b: Optional[NormalizedGstr2bRecord],
    rpr: Optional[NormalizedPurchaseRecord],
    match_status: str,
    match_score: Decimal,
    match_rule: str,
    places: int,
    rounding_mode: str,
) -> Gstr2bVsPrMatch:
    tx2b = quantize_amount(r2b.taxable_value, places, rounding_mode) if r2b else ZERO
    txpr = quantize_amount(rpr.taxable_value, places, rounding_mode) if rpr else ZERO
    i2b = quantize_amount(r2b.igst, places, rounding_mode) if r2b else ZERO
    ipr = quantize_amount(rpr.igst, places, rounding_mode) if rpr else ZERO
    c2b = quantize_amount(r2b.cgst, places, rounding_mode) if r2b else ZERO
    cpr = quantize_amount(rpr.cgst, places, rounding_mode) if rpr else ZERO
    s2b = quantize_amount(r2b.sgst, places, rounding_mode) if r2b else ZERO
    spr = quantize_amount(rpr.sgst, places, rounding_mode) if rpr else ZERO
    cs2b = quantize_amount(r2b.cess, places, rounding_mode) if r2b else ZERO
    cspr = quantize_amount(rpr.cess, places, rounding_mode) if rpr else ZERO

    return Gstr2bVsPrMatch(
        run_id=run_id,
        client_id=client_id,
        gstin_id=gstin_id,
        tax_period=tax_period,
        gstr2b_record_id=r2b.id if r2b else None,
        pr_record_id=rpr.id if rpr else None,
        match_status=match_status,
        match_score=match_score,
        match_rule=match_rule,
        supplier_gstin=(r2b.supplier_gstin if r2b else None) or (rpr.supplier_gstin if rpr else None),
        supplier_name=(r2b.supplier_name if r2b else None) or (rpr.supplier_name if rpr else None),
        doc_type=_doc_type_2b(r2b) if r2b else (rpr.doc_type if rpr else None),
        invoice_number_2b=r2b.invoice_number if r2b else None,
        invoice_number_pr=rpr.invoice_number if rpr else None,
        invoice_date_2b=r2b.invoice_date if r2b else None,
        invoice_date_pr=rpr.invoice_date if rpr else None,
        taxable_2b=tx2b,
        taxable_pr=txpr,
        igst_2b=i2b,
        igst_pr=ipr,
        cgst_2b=c2b,
        cgst_pr=cpr,
        sgst_2b=s2b,
        sgst_pr=spr,
        cess_2b=cs2b,
        cess_pr=cspr,
        diff_taxable=quantize_amount(tx2b - txpr, places, rounding_mode),
        diff_igst=quantize_amount(i2b - ipr, places, rounding_mode),
        diff_cgst=quantize_amount(c2b - cpr, places, rounding_mode),
        diff_sgst=quantize_amount(s2b - spr, places, rounding_mode),
        diff_cess=quantize_amount(cs2b - cspr, places, rounding_mode),
        source_refs_json={
            "gstr2b": r2b.source_ref_json if r2b else None,
            "purchase_register": rpr.source_ref_json if rpr else None,
            "gstr2b_is_amendment": bool(r2b.is_amendment) if r2b else False,
            "gstr2b_original_invoice": r2b.original_invoice_no if r2b else None,
        },
    )


def run_gstr2b_vs_pr_reconciliation(
    db: Session,
    *,
    run_id: int,
    client_id: int,
    gstin_id: int,
    tax_period: str,
    rule_config: dict,
    gstr2b_file_ids: List[int],
    pr_file_ids: List[int],
) -> List[Gstr2bVsPrMatch]:
    """
    Invoice-wise GSTR-2B vs Purchase Register matching engine using Decimal arithmetic.
    Handles exact, tolerance, value/tax mismatch, probable, duplicate, missing, credit notes,
    amendments (matching on current or original invoice number), and import records.
    """
    rounding_cfg = rule_config.get("rounding", {})
    rounding_mode = rounding_cfg.get("mode", "ROUND_HALF_UP")
    places = int(rounding_cfg.get("decimal_places", 2))

    tol_cfg = rule_config.get("matching_tolerances", {})
    taxable_tol = to_decimal(tol_cfg.get("taxable_abs_tolerance", "1.00"))
    tax_tol = to_decimal(tol_cfg.get("tax_abs_tolerance", "1.00"))
    pct_tol = to_decimal(tol_cfg.get("pct_tolerance", "0.50"))
    date_tol_days = int(tol_cfg.get("date_tolerance_days", 3))
    probable_tol = to_decimal(tol_cfg.get("probable_amount_tolerance", "10.00"))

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

    matched_2b: Set[int] = set()
    matched_pr: Set[int] = set()
    matches: List[Gstr2bVsPrMatch] = []

    # Pass 0: Reserve intra-file duplicates before matching so they never double-match PR rows;
    # persist their DUPLICATE match rows after non-duplicate passes so ordering follows original sequence.
    dup_rows: List[Gstr2bVsPrMatch] = []
    for r2b in recs_2b:
        if r2b.is_duplicate_in_file:
            matched_2b.add(r2b.id)
            dup_rows.append(
                _create_match_row(
                    run_id=run_id, client_id=client_id, gstin_id=gstin_id, tax_period=tax_period,
                    r2b=r2b, rpr=None, match_status="DUPLICATE", match_score=Decimal("0.00"),
                    match_rule="Duplicate invoice detected within GSTR-2B file",
                    places=places, rounding_mode=rounding_mode,
                )
            )

    for rpr in recs_pr:
        if rpr.is_duplicate_in_file:
            matched_pr.add(rpr.id)
            dup_rows.append(
                _create_match_row(
                    run_id=run_id, client_id=client_id, gstin_id=gstin_id, tax_period=tax_period,
                    r2b=None, rpr=rpr, match_status="DUPLICATE", match_score=Decimal("0.00"),
                    match_rule="Duplicate invoice detected within Purchase Register",
                    places=places, rounding_mode=rounding_mode,
                )
            )

    # Index PR by (supplier_gstin or '', doc_type, invoice_number_norm)
    pr_by_key: Dict[Tuple[str, str, str], List[NormalizedPurchaseRecord]] = {}
    for rpr in recs_pr:
        if rpr.id in matched_pr:
            continue
        key = (rpr.supplier_gstin or "", rpr.doc_type, rpr.invoice_number_norm)
        pr_by_key.setdefault(key, []).append(rpr)

    # Pass 1: Key match on GSTIN + doc_type + normalized invoice number (or original_invoice_no for B2BA/CDNRA)
    for r2b in recs_2b:
        if r2b.id in matched_2b:
            continue
        dt = _doc_type_2b(r2b)
        candidate_keys = [(r2b.supplier_gstin or "", dt, r2b.invoice_number_norm)]
        if r2b.is_amendment and r2b.original_invoice_no:
            from app.services.normalizer import normalize_invoice_number
            candidate_keys.append((r2b.supplier_gstin or "", dt, normalize_invoice_number(r2b.original_invoice_no)))

        candidates: List[NormalizedPurchaseRecord] = []
        for ck in candidate_keys:
            candidates.extend([c for c in pr_by_key.get(ck, []) if c.id not in matched_pr])
        if not candidates:
            continue

        rpr = candidates[0]
        matched_2b.add(r2b.id)
        matched_pr.add(rpr.id)
        exact, tol_ok, taxable_ok = _tax_components_match(r2b, rpr, taxable_tol, tax_tol, pct_tol)
        days = _date_diff_days(r2b.invoice_date, rpr.invoice_date)

        if exact and days == 0:
            status, score, rule = "EXACT", Decimal("100.00"), "Exact match on GSTIN, Doc Type, Invoice No, Date, Taxable & Tax"
        elif tol_ok and days <= date_tol_days:
            status, score, rule = (
                "TOLERANCE_MATCH",
                Decimal("95.00"),
                f"Matched within configured tolerance (date diff {days}d, values within tolerance)",
            )
        elif not taxable_ok:
            status, score, rule = (
                "VALUE_MISMATCH",
                Decimal("75.00"),
                "GSTIN & Invoice No matched, but Taxable Value differs beyond tolerance",
            )
        else:
            status, score, rule = (
                "TAX_MISMATCH",
                Decimal("80.00"),
                "GSTIN, Invoice No & Taxable Value matched, but tax component(s) IGST/CGST/SGST/Cess or date differ",
            )

        if r2b.is_amendment:
            rule += f" [2B Amendment{f' of {r2b.original_invoice_no}' if r2b.original_invoice_no else ''}]"

        row = _create_match_row(
            run_id=run_id, client_id=client_id, gstin_id=gstin_id, tax_period=tax_period,
            r2b=r2b, rpr=rpr, match_status=status, match_score=score, match_rule=rule,
            places=places, rounding_mode=rounding_mode,
        )
        db.add(row)
        matches.append(row)

    # Pass 2: Probable match (same supplier GSTIN + doc_type, fuzzy invoice number or close amount + close date)
    unmatched_pr_by_gstin: Dict[Tuple[str, str], List[NormalizedPurchaseRecord]] = {}
    for rpr in recs_pr:
        if rpr.id not in matched_pr:
            unmatched_pr_by_gstin.setdefault((rpr.supplier_gstin or "", rpr.doc_type), []).append(rpr)

    for r2b in recs_2b:
        if r2b.id in matched_2b:
            continue
        dt = _doc_type_2b(r2b)
        pool = [c for c in unmatched_pr_by_gstin.get((r2b.supplier_gstin or "", dt), []) if c.id not in matched_pr]
        best_pr: Optional[NormalizedPurchaseRecord] = None
        best_score = Decimal("0.00")
        best_reason = ""

        for cand in pool:
            inv_sim = SequenceMatcher(None, r2b.invoice_number_norm, cand.invoice_number_norm).ratio()
            days = _date_diff_days(r2b.invoice_date, cand.invoice_date)
            amt_diff = abs(to_decimal(r2b.taxable_value) - to_decimal(cand.taxable_value))

            if inv_sim >= 0.78 and amt_diff <= probable_tol:
                sc = Decimal(str(round(inv_sim * 90, 2)))
                if sc > best_score:
                    best_score = sc
                    best_pr = cand
                    best_reason = f"Probable match: invoice number similarity {round(inv_sim * 100, 1)}% & taxable diff {amt_diff}"
            elif days <= date_tol_days and amt_diff <= taxable_tol:
                sc = Decimal("72.00")
                if sc > best_score:
                    best_score = sc
                    best_pr = cand
                    best_reason = f"Probable match: same GSTIN, close date ({days}d) & matching taxable value (inv no differs)"

        if best_pr is not None:
            matched_2b.add(r2b.id)
            matched_pr.add(best_pr.id)
            row = _create_match_row(
                run_id=run_id, client_id=client_id, gstin_id=gstin_id, tax_period=tax_period,
                r2b=r2b, rpr=best_pr, match_status="PROBABLE", match_score=best_score, match_rule=best_reason,
                places=places, rounding_mode=rounding_mode,
            )
            db.add(row)
            matches.append(row)

    # Pass 3: Remaining unmatched -> MISSING_IN_BOOKS / MISSING_IN_2B
    for r2b in recs_2b:
        if r2b.id not in matched_2b:
            row = _create_match_row(
                run_id=run_id, client_id=client_id, gstin_id=gstin_id, tax_period=tax_period,
                r2b=r2b, rpr=None, match_status="MISSING_IN_BOOKS", match_score=Decimal("0.00"),
                match_rule="Present in GSTR-2B but missing in Purchase Register",
                places=places, rounding_mode=rounding_mode,
            )
            db.add(row)
            matches.append(row)

    for rpr in recs_pr:
        if rpr.id not in matched_pr:
            row = _create_match_row(
                run_id=run_id, client_id=client_id, gstin_id=gstin_id, tax_period=tax_period,
                r2b=None, rpr=rpr, match_status="MISSING_IN_2B", match_score=Decimal("0.00"),
                match_rule="Recorded in Purchase Register but not reflected in GSTR-2B",
                places=places, rounding_mode=rounding_mode,
            )
            db.add(row)
            matches.append(row)

    for row in dup_rows:
        db.add(row)
        matches.append(row)

    db.flush()
    return matches
