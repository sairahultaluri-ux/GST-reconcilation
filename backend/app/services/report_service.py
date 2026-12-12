from datetime import datetime, timezone
import io
from typing import List, Optional, Set
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models.client import Client, ClientGSTIN
from app.models.exception import ExceptionItem
from app.models.reconciliation import (
    GSTR9Working,
    ITCRuleComputation,
    ITCWorking,
    Recon1vs3BResult,
    Recon2BvsPRMatch,
    ReconciliationRun,
)

DISCLAIMER_TEXT = (
    "DISCLAIMER: This report assists GST reconciliation and audit working preparation only. "
    "It does not replace professional Chartered Accountant judgment, statutory verification, "
    "or GST Portal filing validation, and does not certify return correctness or file returns."
)

ALL_MODULES = {"GSTR1_VS_3B", "GSTR2B_VS_PR", "ITC", "GSTR9", "EXCEPTIONS"}
MATCHED_CATEGORIES = {"EXACT_MATCH", "TOLERANCE_MATCH", "MANUAL_MATCH"}
MISSING_CATEGORIES = {"MISSING_IN_BOOKS", "MISSING_IN_2B"}
UNRESOLVED_STATUSES = {"OPEN", "IN_REVIEW", "REOPENED"}


def _parse_modules(modules: Optional[str]) -> Set[str]:
    if not modules or modules.strip().upper() in ("", "ALL"):
        return set(ALL_MODULES)
    chosen = {m.strip().upper() for m in modules.split(",") if m.strip()}
    valid = chosen & ALL_MODULES
    return valid if valid else set(ALL_MODULES)


def _expand_match_filter(match_filter: Optional[str]) -> Optional[Set[str]]:
    if not match_filter or match_filter.strip().upper() in ("", "ALL"):
        return None
    key = match_filter.strip().upper()
    if key == "MATCHED_ONLY":
        return set(MATCHED_CATEGORIES)
    if key == "MISMATCHED_AND_MISSING":
        return {"PROBABLE_MATCH", "VALUE_TAX_MISMATCH", "MISSING_IN_BOOKS", "MISSING_IN_2B", "DUPLICATE_IN_BOOKS", "DUPLICATE_IN_2B"}
    if key == "DUPLICATES_ONLY":
        return {"DUPLICATE_IN_BOOKS", "DUPLICATE_IN_2B"}
    return {m.strip().upper() for m in key.split(",") if m.strip()}


def _expand_status_filter(status_filter: Optional[str]) -> Optional[Set[str]]:
    if not status_filter or status_filter.strip().upper() in ("", "ALL"):
        return None
    key = status_filter.strip().upper()
    if key == "UNRESOLVED":
        return set(UNRESOLVED_STATUSES)
    if key == "CLOSED":
        return {"ACCEPTED", "REJECTED", "RESOLVED"}
    return {s.strip().upper() for s in key.split(",") if s.strip()}


def _expand_risk_filter(risk_level: Optional[str]) -> Optional[Set[str]]:
    if not risk_level or risk_level.strip().upper() in ("", "ALL"):
        return None
    key = risk_level.strip().upper()
    if key == "HIGH_CRITICAL":
        return {"HIGH", "CRITICAL"}
    return {r.strip().upper() for r in key.split(",") if r.strip()}


def _style_header(ws, headers: List[str], row_idx: int = 1) -> None:
    fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    font = Font(color="FFFFFF", bold=True, size=10)
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=h)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _query_filtered_runs(
    db: Session,
    *,
    client_id: int,
    gstin_id: int,
    financial_year: str,
    tax_period: str,
    selected_modules: Set[str],
) -> tuple[List[ReconciliationRun], dict[str, ReconciliationRun]]:
    runs = (
        db.query(ReconciliationRun)
        .filter(
            ReconciliationRun.client_id == client_id,
            ReconciliationRun.gstin_id == gstin_id,
            ReconciliationRun.financial_year == financial_year,
        )
        .order_by(ReconciliationRun.id.desc())
        .all()
    )
    recon_modules = selected_modules & {"GSTR1_VS_3B", "GSTR2B_VS_PR", "ITC", "GSTR9"}
    latest_runs: dict[str, ReconciliationRun] = {}
    filtered_runs: List[ReconciliationRun] = []
    for r in runs:
        if recon_modules and r.recon_type not in recon_modules:
            continue
        if r.recon_type == "GSTR9" or tax_period == "ALL" or r.tax_period == tax_period:
            filtered_runs.append(r)
            if r.recon_type not in latest_runs:
                latest_runs[r.recon_type] = r
    return filtered_runs, latest_runs


def _query_filtered_exceptions(
    db: Session,
    *,
    client_id: int,
    gstin_id: int,
    financial_year: str,
    tax_period: str,
    selected_modules: Set[str],
    status_filter: Optional[str],
    risk_level: Optional[str],
) -> List[ExceptionItem]:
    q = db.query(ExceptionItem).filter(
        ExceptionItem.client_id == client_id,
        ExceptionItem.gstin_id == gstin_id,
        ExceptionItem.financial_year == financial_year,
    )
    if tax_period != "ALL":
        q = q.filter(ExceptionItem.tax_period.in_([tax_period, "ANNUAL"]))
    recon_only = selected_modules & {"GSTR1_VS_3B", "GSTR2B_VS_PR", "ITC", "GSTR9"}
    if "EXCEPTIONS" not in selected_modules and recon_only:
        q = q.filter(ExceptionItem.recon_type.in_(list(recon_only)))
    elif selected_modules != ALL_MODULES and "EXCEPTIONS" in selected_modules and recon_only:
        q = q.filter(ExceptionItem.recon_type.in_(list(recon_only)))

    statuses = _expand_status_filter(status_filter)
    if statuses:
        q = q.filter(ExceptionItem.status.in_(list(statuses)))
    risks = _expand_risk_filter(risk_level)
    if risks:
        q = q.filter(ExceptionItem.risk_level.in_(list(risks)))

    return q.order_by(ExceptionItem.id.desc()).all()


def generate_excel_report(
    db: Session,
    *,
    client: Client,
    gstin: ClientGSTIN,
    financial_year: str,
    tax_period: str,
    prepared_by: str,
    modules: Optional[str] = None,
    match_filter: Optional[str] = None,
    exception_status: Optional[str] = None,
    risk_level: Optional[str] = None,
) -> bytes:
    wb = openpyxl.Workbook()
    selected_modules = _parse_modules(modules)
    allowed_matches = _expand_match_filter(match_filter)

    filtered_runs, latest_runs = _query_filtered_runs(
        db,
        client_id=client.id,
        gstin_id=gstin.id,
        financial_year=financial_year,
        tax_period=tax_period,
        selected_modules=selected_modules,
    )

    run_13b = latest_runs.get("GSTR1_VS_3B") if "GSTR1_VS_3B" in selected_modules else None
    run_2bpr = latest_runs.get("GSTR2B_VS_PR") if "GSTR2B_VS_PR" in selected_modules else None
    run_itc = latest_runs.get("ITC") if "ITC" in selected_modules else None
    run_g9 = latest_runs.get("GSTR9") if "GSTR9" in selected_modules else None

    res_13b = db.query(Recon1vs3BResult).filter(Recon1vs3BResult.run_id == run_13b.id).all() if run_13b else []
    matches_2bpr = db.query(Recon2BvsPRMatch).filter(Recon2BvsPRMatch.run_id == run_2bpr.id).all() if run_2bpr else []
    if allowed_matches is not None:
        matches_2bpr = [m for m in matches_2bpr if m.match_category in allowed_matches]
    itc_rows = db.query(ITCWorking).filter(ITCWorking.run_id == run_itc.id).all() if run_itc else []
    itc_rule_rows = (
        db.query(ITCRuleComputation).filter(ITCRuleComputation.run_id == run_itc.id).all() if run_itc else []
    )
    g9_rows = db.query(GSTR9Working).filter(GSTR9Working.run_id == run_g9.id).all() if run_g9 else []
    excs = (
        _query_filtered_exceptions(
            db,
            client_id=client.id,
            gstin_id=gstin.id,
            financial_year=financial_year,
            tax_period=tax_period,
            selected_modules=selected_modules,
            status_filter=exception_status,
            risk_level=risk_level,
        )
        if ("EXCEPTIONS" in selected_modules or selected_modules != ALL_MODULES)
        else []
    )

    # Sheet 1: Executive Summary
    ws_exec = wb.active
    ws_exec.title = "Executive Summary"
    ws_exec["A1"] = "GST AUTOMATION & RECONCILIATION — AUDIT WORKING REPORT"
    ws_exec["A1"].font = Font(size=14, bold=True, color="1E3A5F")
    filter_desc = (
        f"Modules: {', '.join(sorted(selected_modules))} | "
        f"2B vs PR Filter: {match_filter or 'ALL'} | "
        f"Exception Status: {exception_status or 'ALL'} | Risk: {risk_level or 'ALL'}"
    )
    meta_rows = [
        ("Client Legal Name", client.legal_name),
        ("Client Code / PAN", f"{client.client_code} / {client.pan}"),
        ("GSTIN / State", f"{gstin.gstin} ({gstin.state_name})"),
        ("Financial Year / Tax Period", f"{financial_year} / {tax_period}"),
        ("Applied Report Filters", filter_desc),
        ("Prepared By", prepared_by),
        ("Generated At (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")),
        ("Scope & Disclaimer", DISCLAIMER_TEXT),
    ]
    for idx, (k, v) in enumerate(meta_rows, start=3):
        ws_exec.cell(row=idx, column=1, value=k).font = Font(bold=True)
        ws_exec.cell(row=idx, column=2, value=v)
    ws_exec.column_dimensions["A"].width = 28
    ws_exec.column_dimensions["B"].width = 95

    # Sheet 2: Reconciliation Summary (when 1v3B or GSTR9 selected)
    if "GSTR1_VS_3B" in selected_modules or "GSTR9" in selected_modules:
        ws_sum = wb.create_sheet("Reconciliation Summary")
        _style_header(
            ws_sum,
            [
                "Module",
                "Line / Table",
                "Description",
                "Scope",
                "GSTR-1 / 2B Value",
                "GSTR-3B / Books Value",
                "Taxable Diff",
                "Tax Diff",
                "Status",
                "Explanation / Formula",
            ],
        )
        for row in res_13b:
            ws_sum.append(
                [
                    "GSTR-1 vs 3B",
                    f"{row.gstr1_table} vs {row.gstr3b_table}",
                    row.supply_category,
                    row.period_scope,
                    float(row.gstr1_taxable),
                    float(row.gstr3b_taxable),
                    float(row.diff_taxable),
                    float(row.diff_total_tax),
                    row.status,
                    row.explanation,
                ]
            )
        for row in g9_rows:
            ws_sum.append(
                [
                    "GSTR-9 Working",
                    row.table_code,
                    row.description,
                    row.section_name,
                    float(row.gstr1_value or row.gstr2b_value),
                    float(row.gstr3b_value or row.books_value),
                    float(row.variance_amount),
                    0.0,
                    row.review_status,
                    row.calculation_formula,
                ]
            )

    # Sheets 3-5: GSTR-2B vs PR Matched / Mismatched / Missing
    if "GSTR2B_VS_PR" in selected_modules:
        match_headers = [
            "Match Category",
            "Confidence",
            "Supplier GSTIN",
            "Supplier Name",
            "Doc Type",
            "2B Invoice No",
            "PR Invoice No",
            "2B Date",
            "PR Date",
            "2B Taxable",
            "PR Taxable",
            "2B Total Tax",
            "PR Total Tax",
            "Diff Taxable",
            "Diff Tax",
            "Notes",
        ]
        include_matched = allowed_matches is None or bool(allowed_matches & MATCHED_CATEGORIES)
        include_missing = allowed_matches is None or bool(allowed_matches & MISSING_CATEGORIES)
        include_mismatched = allowed_matches is None or bool(
            allowed_matches - MATCHED_CATEGORIES - MISSING_CATEGORIES
        )

        ws_matched = wb.create_sheet("Matched Records") if include_matched else None
        if ws_matched:
            _style_header(ws_matched, match_headers)
        ws_mismatched = wb.create_sheet("Mismatched Records") if include_mismatched else None
        if ws_mismatched:
            _style_header(ws_mismatched, match_headers)
        ws_missing = wb.create_sheet("Missing Records") if include_missing else None
        if ws_missing:
            _style_header(ws_missing, match_headers)

        for m in matches_2bpr:
            tot_2b_tax = m.igst_2b + m.cgst_2b + m.sgst_2b + m.cess_2b
            tot_pr_tax = m.igst_pr + m.cgst_pr + m.sgst_pr + m.cess_pr
            row_vals = [
                m.match_category,
                float(m.confidence_score),
                m.supplier_gstin,
                m.supplier_name,
                m.doc_type,
                m.invoice_number_2b,
                m.invoice_number_pr,
                m.invoice_date_2b,
                m.invoice_date_pr,
                float(m.taxable_2b),
                float(m.taxable_pr),
                float(tot_2b_tax),
                float(tot_pr_tax),
                float(m.diff_taxable),
                float(m.diff_total_tax),
                m.mismatch_reasons or m.manual_reason or "",
            ]
            if m.match_category in MATCHED_CATEGORIES and ws_matched:
                ws_matched.append(row_vals)
            elif m.match_category in MISSING_CATEGORIES and ws_missing:
                ws_missing.append(row_vals)
            elif ws_mismatched:
                ws_mismatched.append(row_vals)

    # Sheet 6: Tax Component Comparison (when 1v3B or 2BvPR selected)
    if "GSTR1_VS_3B" in selected_modules or "GSTR2B_VS_PR" in selected_modules:
        ws_tax = wb.create_sheet("Tax Component Comparison")
        _style_header(
            ws_tax,
            [
                "Source",
                "Line / Invoice",
                "1/2B IGST",
                "3B/PR IGST",
                "Diff IGST",
                "1/2B CGST",
                "3B/PR CGST",
                "Diff CGST",
                "1/2B SGST",
                "3B/PR SGST",
                "Diff SGST",
                "1/2B Cess",
                "3B/PR Cess",
                "Diff Cess",
            ],
        )
        for r in res_13b:
            ws_tax.append(
                [
                    "GSTR-1 vs 3B",
                    r.line_code,
                    float(r.gstr1_igst),
                    float(r.gstr3b_igst),
                    float(r.diff_igst),
                    float(r.gstr1_cgst),
                    float(r.gstr3b_cgst),
                    float(r.diff_cgst),
                    float(r.gstr1_sgst),
                    float(r.gstr3b_sgst),
                    float(r.diff_sgst),
                    float(r.gstr1_cess),
                    float(r.gstr3b_cess),
                    float(r.diff_cess),
                ]
            )
        for m in matches_2bpr:
            ws_tax.append(
                [
                    "GSTR-2B vs PR",
                    m.invoice_number_2b or m.invoice_number_pr,
                    float(m.igst_2b),
                    float(m.igst_pr),
                    float(m.diff_igst),
                    float(m.cgst_2b),
                    float(m.cgst_pr),
                    float(m.diff_cgst),
                    float(m.sgst_2b),
                    float(m.sgst_pr),
                    float(m.diff_sgst),
                    float(m.cess_2b),
                    float(m.cess_pr),
                    float(m.diff_cess),
                ]
            )

    # Sheet 7: Exception Register
    if "EXCEPTIONS" in selected_modules or excs:
        ws_exc = wb.create_sheet("Exception Register")
        _style_header(
            ws_exc,
            ["Exception ID", "Module", "Period", "Category", "Risk", "Status", "Title", "Taxable Diff", "Tax Diff", "Reason", "Reviewer Comments"],
        )
        for e in excs:
            ws_exc.append(
                [
                    e.id,
                    e.recon_type,
                    e.tax_period,
                    e.category,
                    e.risk_level,
                    e.status,
                    e.title,
                    float(e.taxable_diff),
                    float(e.tax_diff),
                    e.reason,
                    e.reviewer_comments or "",
                ]
            )

    # ITC Workings sheet (when ITC selected)
    if "ITC" in selected_modules:
        ws_itc = wb.create_sheet("ITC Workings")
        _style_header(
            ws_itc,
            ["Supplier GSTIN", "Invoice", "2B ITC", "Books ITC", "Classification", "Rule 37 Flag", "Review Status", "Notes"],
        )
        for iw in itc_rows:
            ws_itc.append(
                [
                    iw.supplier_gstin,
                    iw.invoice_number,
                    float(iw.itc_2b_amount),
                    float(iw.itc_books_amount),
                    iw.classification,
                    "YES" if iw.rule_37_flagged else "NO",
                    iw.review_status,
                    iw.reviewer_notes or iw.rule_reference or "",
                ]
            )
        if itc_rule_rows:
            ws_rules = wb.create_sheet("ITC Rule 37-42-43")
            _style_header(
                ws_rules,
                ["Rule Code", "Period", "Computed Reversal", "Computed Reclaim", "Review Status", "Formula Breakdown", "Notes"],
            )
            for rr in itc_rule_rows:
                ws_rules.append(
                    [
                        rr.rule_code,
                        rr.tax_period,
                        float(rr.computed_reversal_amount),
                        float(rr.computed_reclaim_amount),
                        rr.review_status,
                        str(rr.formula_breakdown),
                        rr.notes or "",
                    ]
                )

    # Sheet 8: Source Data References (always included for audit traceability)
    ws_src = wb.create_sheet("Source Data References")
    _style_header(
        ws_src,
        ["Run ID", "Recon Type", "Run #", "Period", "Rule Version", "Source Manifest", "Executed At"],
    )
    for r in filtered_runs:
        ws_src.append(
            [
                r.id,
                r.recon_type,
                r.run_number,
                r.tax_period,
                r.rule_set_version,
                str(r.source_file_manifest),
                r.created_at.isoformat(),
            ]
        )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_pdf_report(
    db: Session,
    *,
    client: Client,
    gstin: ClientGSTIN,
    financial_year: str,
    tax_period: str,
    prepared_by: str,
    reviewed_by: str = "Pending Reviewer Sign-Off",
    modules: Optional[str] = None,
    match_filter: Optional[str] = None,
    exception_status: Optional[str] = None,
    risk_level: Optional[str] = None,
) -> bytes:
    selected_modules = _parse_modules(modules)
    allowed_matches = _expand_match_filter(match_filter)
    _, latest_runs = _query_filtered_runs(
        db,
        client_id=client.id,
        gstin_id=gstin.id,
        financial_year=financial_year,
        tax_period=tax_period,
        selected_modules=selected_modules,
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>GST Automation &amp; Reconciliation Audit Working Report</b>", styles["Title"]))
    elements.append(Spacer(1, 8))
    meta_table = Table(
        [
            ["Client Legal Name", client.legal_name, "GSTIN", f"{gstin.gstin} ({gstin.state_name})"],
            ["Client Code / PAN", f"{client.client_code} / {client.pan}", "FY / Period", f"{financial_year} / {tax_period}"],
            ["Prepared By", prepared_by, "Reviewed By", reviewed_by],
            ["Included Modules", ", ".join(sorted(selected_modules)), "Filters", f"2B: {match_filter or 'ALL'} | Status: {exception_status or 'ALL'} | Risk: {risk_level or 'ALL'}"],
        ],
        colWidths=[115, 250, 100, 270],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EFF4FA")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EFF4FA")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(meta_table)
    elements.append(Spacer(1, 12))

    sec_num = 1

    # GSTR-1 vs 3B Summary
    if "GSTR1_VS_3B" in selected_modules:
        run_13b = latest_runs.get("GSTR1_VS_3B")
        elements.append(Paragraph(f"<b>{sec_num}. GSTR-1 vs GSTR-3B Table-Wise Summary</b>", styles["Heading3"]))
        sec_num += 1
        if run_13b:
            rows_13b = db.query(Recon1vs3BResult).filter(Recon1vs3BResult.run_id == run_13b.id).all()
            t_data = [["Line", "Tables", "GSTR-1 Taxable", "GSTR-3B Taxable", "Taxable Diff", "Tax Diff", "Status"]]
            for r in rows_13b:
                t_data.append(
                    [
                        r.line_code,
                        f"{r.gstr1_table} vs {r.gstr3b_table}",
                        f"{r.gstr1_taxable:,.2f}",
                        f"{r.gstr3b_taxable:,.2f}",
                        f"{r.diff_taxable:,.2f}",
                        f"{r.diff_total_tax:,.2f}",
                        r.status,
                    ]
                )
            t1 = Table(t_data, colWidths=[125, 130, 95, 95, 90, 90, 110])
            t1.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            elements.append(t1)
        else:
            elements.append(Paragraph("No GSTR-1 vs GSTR-3B run available for selected scope.", styles["Normal"]))
        elements.append(Spacer(1, 12))

    # GSTR-2B vs PR Summary
    if "GSTR2B_VS_PR" in selected_modules:
        run_2bpr = latest_runs.get("GSTR2B_VS_PR")
        elements.append(Paragraph(f"<b>{sec_num}. GSTR-2B vs Purchase Register Match Breakdown</b>", styles["Heading3"]))
        sec_num += 1
        if run_2bpr:
            counts = (run_2bpr.summary_metrics or {}).get("counts", {})
            c_rows = [
                [k, str(v)]
                for k, v in counts.items()
                if allowed_matches is None or k in allowed_matches
            ]
            c_data = [["Category", "Invoice Count"]] + (c_rows or [["No matching categories", "0"]])
            t2 = Table(c_data, colWidths=[240, 120])
            t2.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            elements.append(t2)
        else:
            elements.append(Paragraph("No GSTR-2B vs Purchase Register run available for selected scope.", styles["Normal"]))
        elements.append(Spacer(1, 12))

    # ITC Reconciliation Summary
    if "ITC" in selected_modules:
        run_itc = latest_runs.get("ITC")
        elements.append(Paragraph(f"<b>{sec_num}. ITC Reconciliation Summary</b>", styles["Heading3"]))
        sec_num += 1
        if run_itc:
            m = run_itc.summary_metrics or {}
            itc_data = [
                ["Metric", "Amount (INR)"],
                ["GSTR-2B Available ITC", str(m.get("itc_2b_available", "0.00"))],
                ["Books Recorded ITC", str(m.get("itc_books_recorded", "0.00"))],
                ["GSTR-3B Claimed (Table 4A)", str(m.get("itc_3b_claimed", "0.00"))],
                ["Variance (2B vs 3B)", str(m.get("variance_2b_vs_3b", "0.00"))],
                ["Rule 37 Flagged (>180d Unpaid)", str(m.get("rule_37_flagged_amount", "0.00"))],
            ]
            t_itc = Table(itc_data, colWidths=[240, 150])
            t_itc.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            elements.append(t_itc)
        else:
            elements.append(Paragraph("No ITC Reconciliation run available for selected scope.", styles["Normal"]))
        elements.append(Spacer(1, 12))

    # GSTR-9 Annual Working Summary
    if "GSTR9" in selected_modules:
        run_g9 = latest_runs.get("GSTR9")
        elements.append(Paragraph(f"<b>{sec_num}. GSTR-9 Annual Reconciliation Workings</b>", styles["Heading3"]))
        sec_num += 1
        if run_g9:
            g9_rows = db.query(GSTR9Working).filter(GSTR9Working.run_id == run_g9.id).all()
            g9_data = [["Table", "GSTR-1", "GSTR-3B", "GSTR-2B", "Books", "Variance", "Status"]]
            for g in g9_rows:
                g9_data.append(
                    [
                        g.table_code,
                        f"{g.gstr1_value:,.2f}",
                        f"{g.gstr3b_value:,.2f}",
                        f"{g.gstr2b_value:,.2f}",
                        f"{g.books_value:,.2f}",
                        f"{g.variance_amount:,.2f}",
                        g.review_status,
                    ]
                )
            t_g9 = Table(g9_data, colWidths=[120, 95, 95, 95, 95, 95, 140])
            t_g9.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            elements.append(t_g9)
        else:
            elements.append(Paragraph("No GSTR-9 Annual Working run available for selected FY.", styles["Normal"]))
        elements.append(Spacer(1, 12))

    # Exceptions
    if "EXCEPTIONS" in selected_modules:
        excs = _query_filtered_exceptions(
            db,
            client_id=client.id,
            gstin_id=gstin.id,
            financial_year=financial_year,
            tax_period=tax_period,
            selected_modules=selected_modules,
            status_filter=exception_status,
            risk_level=risk_level,
        )[:25]
        elements.append(Paragraph(f"<b>{sec_num}. Exception Register (Top 25 Matching Filters)</b>", styles["Heading3"]))
        if excs:
            e_data = [["ID", "Module", "Risk", "Status", "Title", "Tax Diff"]]
            for e in excs:
                e_data.append([str(e.id), e.recon_type, e.risk_level, e.status, e.title[:58], f"{e.tax_diff:,.2f}"])
            t3 = Table(e_data, colWidths=[40, 95, 65, 80, 355, 100])
            t3.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            elements.append(t3)
        else:
            elements.append(Paragraph("No exceptions recorded for selected filters.", styles["Normal"]))
        elements.append(Spacer(1, 14))

    elements.append(Paragraph(f"<b>Scope, Limitations &amp; Disclaimer:</b> {DISCLAIMER_TEXT}", styles["Normal"]))
    doc.build(elements)
    return buf.getvalue()
