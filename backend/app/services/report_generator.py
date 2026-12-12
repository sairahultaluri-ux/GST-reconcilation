import io
import json
from typing import List

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.core.decimal_utils import to_decimal
from app.models.client import Client, ClientGstin
from app.models.reconciliation import (
    ExceptionItem,
    Gstr1Vs3bResult,
    Gstr2bVsPrMatch,
    Gstr9Working,
    ItcReconciliationItem,
    ReconciliationRun,
)
from app.models.user import User

DISCLAIMER_TEXT = (
    "DISCLAIMER: This report assists Chartered Accountants and audit teams in GST reconciliation and working "
    "preparation. It does not replace professional judgment, legal eligibility determination, or GST portal filing validation."
)


def _style_sheet(ws, headers: List[str], rows: List[List]) -> None:
    navy_fill = PatternFill(start_color="0F2942", end_color="0F2942", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row in rows:
        ws.append(row)

    ws.freeze_panes = "A2"
    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max(
            [len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(1, min(ws.max_row + 1, 200))]
            + [12]
        )
        ws.column_dimensions[col_letter].width = min(max_len + 4, 42)


def generate_excel_report(db: Session, run: ReconciliationRun) -> bytes:
    client = db.query(Client).filter(Client.id == run.client_id).first()
    gstin = db.query(ClientGstin).filter(ClientGstin.id == run.gstin_id).first()

    r1v3b = db.query(Gstr1Vs3bResult).filter(Gstr1Vs3bResult.run_id == run.id).all()
    m2b = db.query(Gstr2bVsPrMatch).filter(Gstr2bVsPrMatch.run_id == run.id).all()
    itc_items = db.query(ItcReconciliationItem).filter(ItcReconciliationItem.run_id == run.id).all()
    g9_items = db.query(Gstr9Working).filter(Gstr9Working.run_id == run.id).all()
    excs = db.query(ExceptionItem).filter(ExceptionItem.run_id == run.id).all()

    wb = openpyxl.Workbook()

    # 1. Executive Summary
    ws_sum = wb.active
    ws_sum.title = "Executive Summary"
    metrics = run.summary_metrics_json or {}
    summary_rows = [
        ["Client Legal Name", client.legal_name if client else ""],
        ["GSTIN", gstin.gstin if gstin else ""],
        ["State", f"{gstin.state_code} - {gstin.state_name}" if gstin else ""],
        ["Financial Year", run.financial_year],
        ["Tax Period", run.tax_period],
        ["Run Number / Type", f"Run #{run.run_number} ({run.run_type})"],
        ["Run Status", run.status],
        ["Matched Records (2B vs PR)", metrics.get("matched_count", 0)],
        ["Mismatched Records (2B vs PR)", metrics.get("mismatched_count", 0)],
        ["Missing Records (2B vs PR)", metrics.get("missing_count", 0)],
        ["GSTR-1 vs 3B Mismatched Tables", metrics.get("gstr1_vs_3b_mismatches", 0)],
        ["Total Exceptions", metrics.get("exceptions_total", 0)],
        ["Open High-Risk Exceptions", metrics.get("high_risk_exceptions", 0)],
        ["Total Taxable Difference", metrics.get("total_taxable_diff", "0.00")],
        ["Total Tax Difference", metrics.get("total_tax_diff", "0.00")],
        ["Disclaimer", DISCLAIMER_TEXT],
    ]
    _style_sheet(ws_sum, ["Particulars", "Value"], summary_rows)

    # 2. GSTR-1 vs 3B Reconciliation Summary
    ws_1v3b = wb.create_sheet("GSTR-1 vs 3B")
    _style_sheet(
        ws_1v3b,
        [
            "Category", "GSTR-1 Tables", "GSTR-3B Table",
            "GSTR-1 Taxable", "GSTR-3B Taxable", "Diff Taxable", "% Diff Taxable",
            "GSTR-1 IGST", "GSTR-3B IGST", "Diff IGST",
            "GSTR-1 CGST", "GSTR-3B CGST", "Diff CGST",
            "GSTR-1 SGST", "GSTR-3B SGST", "Diff SGST",
            "GSTR-1 Cess", "GSTR-3B Cess", "Diff Cess",
            "Status", "Explanation",
        ],
        [
            [
                r.category_label, r.gstr1_tables, r.gstr3b_table,
                float(r.gstr1_taxable), float(r.gstr3b_taxable), float(r.diff_taxable), float(r.pct_diff_taxable),
                float(r.gstr1_igst), float(r.gstr3b_igst), float(r.diff_igst),
                float(r.gstr1_cgst), float(r.gstr3b_cgst), float(r.diff_cgst),
                float(r.gstr1_sgst), float(r.gstr3b_sgst), float(r.diff_sgst),
                float(r.gstr1_cess), float(r.gstr3b_cess), float(r.diff_cess),
                r.status, r.explanation,
            ]
            for r in r1v3b
        ],
    )

    def _match_row(m: Gstr2bVsPrMatch) -> List:
        return [
            m.match_status, float(m.match_score), m.supplier_gstin or "", m.supplier_name or "",
            m.doc_type or "", m.invoice_number_2b or "", m.invoice_number_pr or "",
            m.invoice_date_2b.isoformat() if m.invoice_date_2b else "",
            m.invoice_date_pr.isoformat() if m.invoice_date_pr else "",
            float(m.taxable_2b), float(m.taxable_pr), float(m.diff_taxable),
            float(m.igst_2b), float(m.igst_pr), float(m.diff_igst),
            float(m.cgst_2b), float(m.cgst_pr), float(m.diff_cgst),
            float(m.sgst_2b), float(m.sgst_pr), float(m.diff_sgst),
            float(m.cess_2b), float(m.cess_pr), float(m.diff_cess),
            m.match_rule,
        ]

    match_headers = [
        "Match Status", "Score", "Supplier GSTIN", "Supplier Name", "Doc Type",
        "2B Invoice No", "PR Invoice No", "2B Date", "PR Date",
        "2B Taxable", "PR Taxable", "Diff Taxable",
        "2B IGST", "PR IGST", "Diff IGST",
        "2B CGST", "PR CGST", "Diff CGST",
        "2B SGST", "PR SGST", "Diff SGST",
        "2B Cess", "PR Cess", "Diff Cess",
        "Rule / Notes",
    ]

    # 3. Matched Records
    ws_matched = wb.create_sheet("Matched Records")
    _style_sheet(
        ws_matched,
        match_headers,
        [_match_row(m) for m in m2b if m.match_status in ("EXACT", "TOLERANCE_MATCH", "MANUAL_MATCHED")],
    )

    # 4. Mismatched Records
    ws_mismatch = wb.create_sheet("Mismatched Records")
    _style_sheet(
        ws_mismatch,
        match_headers,
        [_match_row(m) for m in m2b if m.match_status in ("VALUE_MISMATCH", "TAX_MISMATCH", "PROBABLE", "DUPLICATE")],
    )

    # 5. Missing Records
    ws_missing = wb.create_sheet("Missing Records")
    _style_sheet(
        ws_missing,
        match_headers,
        [_match_row(m) for m in m2b if m.match_status in ("MISSING_IN_BOOKS", "MISSING_IN_2B")],
    )

    # 6. Tax Component Comparison
    ws_tax = wb.create_sheet("Tax Component Comparison")
    t_rows = []
    for comp, attr_2b, attr_pr in [("IGST", "igst_2b", "igst_pr"), ("CGST", "cgst_2b", "cgst_pr"), ("SGST", "sgst_2b", "sgst_pr"), ("Cess", "cess_2b", "cess_pr")]:
        s2b = sum(to_decimal(getattr(m, attr_2b)) for m in m2b)
        spr = sum(to_decimal(getattr(m, attr_pr)) for m in m2b)
        t_rows.append(["GSTR-2B vs Purchase Register", comp, float(s2b), float(spr), float(s2b - spr)])
    for comp, a1, a3 in [("IGST", "gstr1_igst", "gstr3b_igst"), ("CGST", "gstr1_cgst", "gstr3b_cgst"), ("SGST", "gstr1_sgst", "gstr3b_sgst"), ("Cess", "gstr1_cess", "gstr3b_cess")]:
        s1 = sum(to_decimal(getattr(r, a1)) for r in r1v3b if r.status != "INFO_ONLY")
        s3 = sum(to_decimal(getattr(r, a3)) for r in r1v3b if r.status != "INFO_ONLY")
        t_rows.append(["GSTR-1 vs GSTR-3B (Outward)", comp, float(s1), float(s3), float(s1 - s3)])
    _style_sheet(ws_tax, ["Scope", "Tax Component", "Portal / Return A", "Books / Return B", "Difference"], t_rows)

    # 7. ITC & Rules 37/42/43
    ws_itc = wb.create_sheet("ITC Reconciliation")
    _style_sheet(
        ws_itc,
        [
            "Classification", "Particulars",
            "2B IGST", "2B CGST", "2B SGST",
            "Books IGST", "Books CGST", "Books SGST",
            "3B IGST", "3B CGST", "3B SGST",
            "Var IGST", "Var CGST", "Var SGST",
            "Rule Reference", "Review Status", "Working Details",
        ],
        [
            [
                it.classification, it.particulars,
                float(it.itc_2b_igst), float(it.itc_2b_cgst), float(it.itc_2b_sgst),
                float(it.itc_books_igst), float(it.itc_books_cgst), float(it.itc_books_sgst),
                float(it.itc_3b_igst), float(it.itc_3b_cgst), float(it.itc_3b_sgst),
                float(it.variance_igst), float(it.variance_cgst), float(it.variance_sgst),
                it.rule_reference or "", it.review_status, json.dumps(it.calculation_json),
            ]
            for it in itc_items
        ],
    )

    # 8. GSTR-9 Workings
    if g9_items:
        ws_g9 = wb.create_sheet("GSTR-9 Workings")
        _style_sheet(
            ws_g9,
            ["GSTR-9 Table", "Section", "Description", "Taxable", "IGST", "CGST", "SGST", "Cess", "Comparison/Books", "Variance", "Formula"],
            [
                [
                    g.gstr9_table, g.section_group, g.description,
                    float(g.taxable_value), float(g.igst), float(g.cgst), float(g.sgst), float(g.cess),
                    float(g.books_value), float(g.variance), g.formula_explanation,
                ]
                for g in g9_items
            ],
        )

    # 9. Exception Register
    ws_exc = wb.create_sheet("Exception Register")
    _style_sheet(
        ws_exc,
        ["ID", "Module", "Category", "Risk", "Status", "Title", "Amount Diff", "Tax Diff", "Reason", "Reviewer Comments"],
        [
            [
                e.id, e.module, e.category, e.risk_level, e.status, e.title,
                float(e.amount_diff), float(e.tax_diff), e.reason, e.reviewer_comments or "",
            ]
            for e in excs
        ],
    )

    # 10. Source Data References
    ws_src = wb.create_sheet("Source References")
    src_rows = []
    for rt, files in (run.input_files_snapshot_json or {}).items():
        file_list = files if isinstance(files, list) else ([files] if isinstance(files, dict) else [])
        for f in file_list:
            if isinstance(f, dict):
                src_rows.append([
                    rt,
                    f.get("file_id") or f.get("batch_id"),
                    f.get("filename"),
                    f.get("period") or run.tax_period,
                    f.get("sha256"),
                ])
    _style_sheet(ws_src, ["Return Type", "File ID", "Filename", "Period", "SHA-256 Hash"], src_rows)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_pdf_report(db: Session, run: ReconciliationRun) -> bytes:
    client = db.query(Client).filter(Client.id == run.client_id).first()
    gstin = db.query(ClientGstin).filter(ClientGstin.id == run.gstin_id).first()
    preparer = db.query(User).filter(User.id == run.triggered_by).first() if run.triggered_by else None
    reviewer = db.query(User).filter(User.id == run.signed_off_by).first() if run.signed_off_by else None

    r1v3b = db.query(Gstr1Vs3bResult).filter(Gstr1Vs3bResult.run_id == run.id).all()
    excs = db.query(ExceptionItem).filter(ExceptionItem.run_id == run.id).order_by(ExceptionItem.risk_level.asc()).limit(25).all()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>GST Automation & Reconciliation Report</b>", styles["Title"]))
    elements.append(Spacer(1, 6))

    meta_data = [
        ["Client Legal Name", client.legal_name if client else "-", "GSTIN", gstin.gstin if gstin else "-"],
        ["State", f"{gstin.state_code} ({gstin.state_name})" if gstin else "-", "Registration Type", gstin.registration_type if gstin else "-"],
        ["Financial Year", run.financial_year, "Tax Period / Scope", f"{run.tax_period} ({run.run_type})"],
        ["Run Number", f"Run #{run.run_number}", "Run Status", run.status],
        ["Prepared By", preparer.full_name if preparer else "System", "Reviewed / Signed Off By", reviewer.full_name if reviewer else "Pending Review"],
    ]
    meta_tbl = Table(meta_data, colWidths=[120, 240, 130, 240])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8EEF5")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#E8EEF5")),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(meta_tbl)
    elements.append(Spacer(1, 12))

    # Executive Summary Metrics
    metrics = run.summary_metrics_json or {}
    elements.append(Paragraph("<b>Executive Reconciliation Summary</b>", styles["Heading2"]))
    sum_tbl = Table(
        [
            ["Matched (2B vs PR)", "Mismatched (2B vs PR)", "Missing (2B vs PR)", "1 vs 3B Mismatches", "Total Exceptions", "Open High Risk", "Total Taxable Diff", "Total Tax Diff"],
            [
                str(metrics.get("matched_count", 0)),
                str(metrics.get("mismatched_count", 0)),
                str(metrics.get("missing_count", 0)),
                str(metrics.get("gstr1_vs_3b_mismatches", 0)),
                str(metrics.get("exceptions_total", 0)),
                str(metrics.get("high_risk_exceptions", 0)),
                str(metrics.get("total_taxable_diff", "0.00")),
                str(metrics.get("total_tax_diff", "0.00")),
            ],
        ],
        colWidths=[88, 95, 90, 95, 85, 85, 95, 95],
    )
    sum_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2942")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(sum_tbl)
    elements.append(Spacer(1, 12))

    if r1v3b:
        elements.append(Paragraph("<b>GSTR-1 vs GSTR-3B Table Summary</b>", styles["Heading2"]))
        r1_rows = [["GSTR-3B Table", "Category", "GSTR-1 Taxable", "GSTR-3B Taxable", "Taxable Diff", "Tax Diff", "Status"]]
        for r in r1v3b:
            td = to_decimal(r.diff_igst) + to_decimal(r.diff_cgst) + to_decimal(r.diff_sgst) + to_decimal(r.diff_cess)
            r1_rows.append([
                r.gstr3b_table, r.category_label[:48], str(r.gstr1_taxable), str(r.gstr3b_taxable),
                str(r.diff_taxable), str(td), r.status,
            ])
        r1_tbl = Table(r1_rows, colWidths=[75, 225, 90, 90, 80, 80, 90])
        r1_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(r1_tbl)
        elements.append(Spacer(1, 12))

    if excs:
        elements.append(Paragraph("<b>Key Exceptions & Audit Findings (Top 25)</b>", styles["Heading2"]))
        exc_rows = [["Module", "Category", "Risk", "Status", "Title", "Amount Diff", "Tax Diff"]]
        for e in excs:
            exc_rows.append([e.module, e.category, e.risk_level, e.status, e.title[:52], str(e.amount_diff), str(e.tax_diff)])
        exc_tbl = Table(exc_rows, colWidths=[70, 85, 55, 70, 290, 80, 80])
        exc_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2942")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(exc_tbl)
        elements.append(Spacer(1, 12))

    elements.append(Paragraph("<b>Scope, Limitations & Statutory Disclaimer</b>", styles["Heading3"]))
    elements.append(
        Paragraph(
            f"{DISCLAIMER_TEXT} GSTR-3B is a summary return; GSTR-1 vs GSTR-3B reconciliation is performed strictly at table-summary level. "
            "Legal ITC eligibility (including Sec 17(5), Rule 37, Rule 42, Rule 43) requires professional verification by the engagement team.",
            styles["Normal"],
        )
    )

    doc.build(elements)
    return buf.getvalue()
