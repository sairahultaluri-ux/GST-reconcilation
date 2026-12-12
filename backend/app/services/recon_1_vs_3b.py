from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.reconciliation import Recon1vs3BResult, ReconciliationRun
from app.models.records import GSTR1Record, GSTR3BSummary
from app.services.recon_helpers import (
    build_batch_manifest_entry,
    create_exception,
    get_active_rule_set,
    get_client_settings_or_default,
    get_latest_parsed_batch,
    is_within_tolerance,
    next_run_number,
)


def _bucket_gstr1_record(rec: GSTR1Record) -> str:
    rt = (rec.return_table or "").upper()
    if rec.is_amendment or rt in ("9A", "9C"):
        return rt if rt in ("9A", "9C") else "9A"
    if rt == "4B" or rec.is_reverse_charge:
        return "4B"
    if rt in ("6A", "6B", "6C"):
        return rt
    if rt in ("8_NIL", "8_EXEMPT", "8"):
        return "8_NIL"
    if rt == "8_NONGST":
        return "8_NONGST"
    if rt == "9B":
        st = (rec.supply_type or "").upper()
        return "9B_ZERO_RATED" if "ZERO" in st or "EXP" in st or "SEZ" in st else "9B_TAXABLE"
    return rt if rt in ("4A", "4C", "5A", "7") else "4A"


def run_gstr1_vs_3b(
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
) -> ReconciliationRun:
    batch_1 = get_latest_parsed_batch(db, client_id, gstin_id, "GSTR1", financial_year, tax_period)
    batch_3b = get_latest_parsed_batch(db, client_id, gstin_id, "GSTR3B", financial_year, tax_period)
    if not batch_1 or not batch_3b:
        missing = []
        if not batch_1:
            missing.append("GSTR-1")
        if not batch_3b:
            missing.append("GSTR-3B")
        raise ValueError(
            f"Cannot run GSTR-1 vs GSTR-3B reconciliation: missing parsed upload(s) for {', '.join(missing)} "
            f"(Period {tax_period}, FY {financial_year})."
        )

    settings_obj = get_client_settings_or_default(db, client_id)
    amt_tol = amount_tolerance if amount_tolerance is not None else settings_obj.amount_tolerance
    pct_tol = percentage_tolerance if percentage_tolerance is not None else settings_obj.percentage_tolerance
    rule_set = get_active_rule_set(db, rule_set_version or settings_obj.active_rule_set_version)

    g1_rows = db.query(GSTR1Record).filter(GSTR1Record.upload_batch_id == batch_1.id).all()
    g3b_rows = db.query(GSTR3BSummary).filter(GSTR3BSummary.upload_batch_id == batch_3b.id).all()

    g1_buckets: Dict[str, Dict[str, Any]] = {}
    for rec in g1_rows:
        bkey = _bucket_gstr1_record(rec)
        bucket = g1_buckets.setdefault(
            bkey,
            {
                "taxable": Decimal("0.00"),
                "igst": Decimal("0.00"),
                "cgst": Decimal("0.00"),
                "sgst": Decimal("0.00"),
                "cess": Decimal("0.00"),
                "refs": [],
            },
        )
        tx = rec.nil_exempt_non_gst if bkey in ("8_NIL", "8_EXEMPT", "8_NONGST") and rec.taxable_value == 0 else rec.taxable_value
        bucket["taxable"] += tx
        bucket["igst"] += rec.igst
        bucket["cgst"] += rec.cgst
        bucket["sgst"] += rec.sgst
        bucket["cess"] += rec.cess
        if len(bucket["refs"]) < 25 and rec.raw_record_ref:
            bucket["refs"].append(rec.raw_record_ref)

    g3b_by_table: Dict[str, Dict[str, Any]] = {}
    for row in g3b_rows:
        tcode = row.return_table.strip()
        blk = g3b_by_table.setdefault(
            tcode,
            {
                "taxable": Decimal("0.00"),
                "igst": Decimal("0.00"),
                "cgst": Decimal("0.00"),
                "sgst": Decimal("0.00"),
                "cess": Decimal("0.00"),
                "refs": [],
            },
        )
        blk["taxable"] += row.taxable_value
        blk["igst"] += row.igst
        blk["cgst"] += row.cgst
        blk["sgst"] += row.sgst
        blk["cess"] += row.cess
        if row.raw_record_ref:
            blk["refs"].append(row.raw_record_ref)

    run = ReconciliationRun(
        client_id=client_id,
        gstin_id=gstin_id,
        recon_type="GSTR1_VS_3B",
        financial_year=financial_year,
        tax_period=tax_period,
        run_number=next_run_number(db, client_id, gstin_id, "GSTR1_VS_3B", financial_year, tax_period),
        status="COMPLETED",
        rule_set_version=rule_set.version,
        source_file_manifest={
            "GSTR1": build_batch_manifest_entry(batch_1),
            "GSTR3B": build_batch_manifest_entry(batch_3b),
        },
        config_snapshot={
            "amount_tolerance": str(amt_tol),
            "percentage_tolerance": str(pct_tol),
            "note": "GSTR-3B is a summary return; comparison is strictly table-wise summary level, not invoice level.",
        },
        executed_by_id=executed_by_id,
    )
    db.add(run)
    db.flush()

    amendment_bucket_taxable = sum(
        (g1_buckets.get(t, {}).get("taxable", Decimal("0.00")) for t in ("9A", "9C")),
        Decimal("0.00"),
    )
    amendment_bucket_tax = sum(
        (
            g1_buckets.get(t, {}).get("igst", Decimal("0.00"))
            + g1_buckets.get(t, {}).get("cgst", Decimal("0.00"))
            + g1_buckets.get(t, {}).get("sgst", Decimal("0.00"))
            + g1_buckets.get(t, {}).get("cess", Decimal("0.00"))
            for t in ("9A", "9C")
        ),
        Decimal("0.00"),
    )

    total_matched = 0
    total_mismatched = 0
    total_tax_diff = Decimal("0.00")
    total_taxable_diff = Decimal("0.00")

    for mapping in rule_set.table_mappings:
        line_code = mapping["line_code"]
        g1_tables: List[str] = mapping["gstr1_tables"]
        g3b_table: str = mapping["gstr3b_table"]
        scope: str = mapping.get("period_scope", "CURRENT_PERIOD")
        is_amend = bool(mapping.get("is_amendment", False))

        g1_tx = sum((g1_buckets.get(t, {}).get("taxable", Decimal("0.00")) for t in g1_tables), Decimal("0.00"))
        g1_i = sum((g1_buckets.get(t, {}).get("igst", Decimal("0.00")) for t in g1_tables), Decimal("0.00"))
        g1_c = sum((g1_buckets.get(t, {}).get("cgst", Decimal("0.00")) for t in g1_tables), Decimal("0.00"))
        g1_s = sum((g1_buckets.get(t, {}).get("sgst", Decimal("0.00")) for t in g1_tables), Decimal("0.00"))
        g1_cs = sum((g1_buckets.get(t, {}).get("cess", Decimal("0.00")) for t in g1_tables), Decimal("0.00"))
        g1_refs = [ref for t in g1_tables for ref in g1_buckets.get(t, {}).get("refs", [])]

        if scope == "AMENDMENT_PRIOR_PERIOD":
            g3b_tx = g3b_i = g3b_c = g3b_s = g3b_cs = Decimal("0.00")
            g3b_refs: List[str] = []
            diff_tx = g1_tx
            diff_i, diff_c, diff_s, diff_cs = g1_i, g1_c, g1_s, g1_cs
            diff_tot_tax = diff_i + diff_c + diff_s + diff_cs
            diff_pct = Decimal("0.0000")
            status = "INFO_ONLY"
            explanation = (
                "Prior-period amendments reported in GSTR-1 Tables 9A/9C during this tax period. "
                "Shown separately from current-period invoices to prevent double counting; net tax impact is reflected in GSTR-3B Table 3.1(a)/(b)."
            )
        elif scope == "DISCLOSURE_ONLY":
            g3b_blk = g3b_by_table.get(g3b_table, {})
            g3b_tx = g3b_blk.get("taxable", Decimal("0.00"))
            g3b_i = g3b_blk.get("igst", Decimal("0.00"))
            g3b_c = g3b_blk.get("cgst", Decimal("0.00"))
            g3b_s = g3b_blk.get("sgst", Decimal("0.00"))
            g3b_cs = g3b_blk.get("cess", Decimal("0.00"))
            g3b_refs = g3b_blk.get("refs", [])
            diff_tx = g1_tx - g3b_tx
            diff_i = g1_i - g3b_i
            diff_c = g1_c - g3b_c
            diff_s = g1_s - g3b_s
            diff_cs = g1_cs - g3b_cs
            diff_tot_tax = diff_i + diff_c + diff_s + diff_cs
            diff_pct = Decimal("0.0000")
            status = "INFO_ONLY"
            explanation = (
                "Non-comparable statutory tables: GSTR-1 Table 4B reports outward supplies on which recipient pays RCM; "
                "GSTR-3B Table 3.1(d) reports inward supplies on which this taxpayer pays RCM. Disclosed side-by-side without false mismatch."
            )
        else:
            g3b_blk = g3b_by_table.get(g3b_table, {})
            g3b_tx = g3b_blk.get("taxable", Decimal("0.00"))
            g3b_i = g3b_blk.get("igst", Decimal("0.00"))
            g3b_c = g3b_blk.get("cgst", Decimal("0.00"))
            g3b_s = g3b_blk.get("sgst", Decimal("0.00"))
            g3b_cs = g3b_blk.get("cess", Decimal("0.00"))
            g3b_refs = g3b_blk.get("refs", [])

            diff_tx = g1_tx - g3b_tx
            diff_i = g1_i - g3b_i
            diff_c = g1_c - g3b_c
            diff_s = g1_s - g3b_s
            diff_cs = g1_cs - g3b_cs
            diff_tot_tax = diff_i + diff_c + diff_s + diff_cs

            base = g3b_tx if g3b_tx != Decimal("0.00") else g1_tx
            if base != Decimal("0.00"):
                diff_pct = ((abs(diff_tx) / abs(base)) * Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            else:
                diff_pct = Decimal("0.0000")

            tx_ok = is_within_tolerance(diff_tx, g3b_tx, amt_tol, pct_tol)
            tax_ok = (
                is_within_tolerance(diff_i, g3b_i, amt_tol, pct_tol)
                and is_within_tolerance(diff_c, g3b_c, amt_tol, pct_tol)
                and is_within_tolerance(diff_s, g3b_s, amt_tol, pct_tol)
                and is_within_tolerance(diff_cs, g3b_cs, amt_tol, pct_tol)
            )

            if diff_tx == 0 and diff_tot_tax == 0:
                status = "MATCHED"
                total_matched += 1
                explanation = "GSTR-1 and GSTR-3B summary totals agree exactly across taxable value and all tax heads."
            elif tx_ok and tax_ok:
                status = "WITHIN_TOLERANCE"
                total_matched += 1
                explanation = "Minor rounding/tolerance variance within configured thresholds."
            else:
                status = "MISMATCHED"
                total_mismatched += 1
                total_taxable_diff += diff_tx
                total_tax_diff += diff_tot_tax
                amend_hint = ""
                if line_code == "OUTWARD_TAXABLE" and amendment_bucket_tax != Decimal("0.00"):
                    if abs(diff_tot_tax + amendment_bucket_tax) <= amt_tol:
                        amend_hint = (
                            f" Note: Prior-period amendments in GSTR-1 Tables 9A/9C (Tax ₹{amendment_bucket_tax}) "
                            "fully explain the variance against GSTR-3B Table 3.1(a)."
                        )
                    else:
                        amend_hint = (
                            f" Check prior-period amendments in GSTR-1 Tables 9A/9C (Taxable ₹{amendment_bucket_taxable}, "
                            f"Tax ₹{amendment_bucket_tax}) which may be included in 3.1(a)."
                        )
                explanation = (
                    f"Variance detected between GSTR-1 ({', '.join(g1_tables)}) and GSTR-3B ({g3b_table}): "
                    f"Taxable diff ₹{diff_tx}, IGST diff ₹{diff_i}, CGST diff ₹{diff_c}, SGST diff ₹{diff_s}, Cess diff ₹{diff_cs}."
                    + amend_hint
                )

        res_row = Recon1vs3BResult(
            run_id=run.id,
            client_id=client_id,
            gstin_id=gstin_id,
            financial_year=financial_year,
            tax_period=tax_period,
            line_code=line_code,
            supply_category=mapping["supply_category"],
            gstr1_table=", ".join(g1_tables),
            gstr3b_table=g3b_table,
            period_scope=scope,
            is_amendment=is_amend,
            gstr1_taxable=g1_tx,
            gstr1_igst=g1_i,
            gstr1_cgst=g1_c,
            gstr1_sgst=g1_s,
            gstr1_cess=g1_cs,
            gstr3b_taxable=g3b_tx,
            gstr3b_igst=g3b_i,
            gstr3b_cgst=g3b_c,
            gstr3b_sgst=g3b_s,
            gstr3b_cess=g3b_cs,
            diff_taxable=diff_tx,
            diff_igst=diff_i,
            diff_cgst=diff_c,
            diff_sgst=diff_s,
            diff_cess=diff_cs,
            diff_total_tax=diff_tot_tax,
            diff_percentage=diff_pct,
            status=status,
            explanation=explanation,
            source_trace={
                "gstr1_batch_id": batch_1.id,
                "gstr3b_batch_id": batch_3b.id,
                "gstr1_sample_refs": g1_refs[:10],
                "gstr3b_refs": g3b_refs[:10],
                "rule_reference": rule_set.source_reference,
            },
        )
        db.add(res_row)
        db.flush()

        if status == "MISMATCHED":
            create_exception(
                db,
                client_id=client_id,
                gstin_id=gstin_id,
                run_id=run.id,
                recon_type="GSTR1_VS_3B",
                financial_year=financial_year,
                tax_period=tax_period,
                category="MISMATCHED",
                title=f"GSTR-1 vs 3B Variance: {line_code} ({g3b_table})",
                reason=explanation,
                taxable_diff=diff_tx,
                tax_diff=diff_tot_tax,
                source_references={
                    "gstr1_tables": g1_tables,
                    "gstr3b_table": g3b_table,
                    "gstr1_batch_id": batch_1.id,
                    "gstr3b_batch_id": batch_3b.id,
                },
                actor_id=executed_by_id,
            )

    run.summary_metrics = {
        "matched_lines": total_matched,
        "mismatched_lines": total_mismatched,
        "total_taxable_diff": str(total_taxable_diff),
        "total_tax_diff": str(total_tax_diff),
        "amendment_9a_9c_taxable": str(amendment_bucket_taxable),
        "amendment_9a_9c_tax": str(amendment_bucket_tax),
        "note": "Summary table-level reconciliation only; GSTR-3B does not contain invoice-level rows.",
    }
    db.commit()
    db.refresh(run)
    return run
