import io
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import pdfplumber

from app.services.normalizer import normalize_gstin, normalize_tax_period, to_decimal

MONTH_NAME_TO_MM = {
    "january": "01",
    "jan": "01",
    "february": "02",
    "feb": "02",
    "march": "03",
    "mar": "03",
    "april": "04",
    "apr": "04",
    "may": "05",
    "june": "06",
    "jun": "06",
    "july": "07",
    "jul": "07",
    "august": "08",
    "aug": "08",
    "september": "09",
    "sep": "09",
    "sept": "09",
    "october": "10",
    "oct": "10",
    "november": "11",
    "nov": "11",
    "december": "12",
    "dec": "12",
}

WATERMARK_PREFIX_RE = re.compile(r"^[FINALDRT]\s*\n\s*")
WATERMARK_MID_RE = re.compile(r"\s+[FINALDRT]\s+(?=\d)")


def _clean_cell(cell: Any) -> str:
    if cell is None:
        return ""
    s = str(cell).strip()
    # Strip GST Portal diagonal watermark letters ("FINAL", "DRAFT") injected into cells
    s = WATERMARK_PREFIX_RE.sub("", s)
    s = re.sub(r"\n[FINALDRT]\n", "\n", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _parse_money_cell(cell: Any) -> Decimal:
    s = _clean_cell(cell)
    if not s or s in ("-", "--", "NA"):
        return Decimal("0.00")
    # Remove stray single watermark letters ("F", "I", "N", "A", "L", "D", "R", "T") anywhere in numeric cell
    s = re.sub(r"\b[A-Za-z]\b", "", s)
    s = re.sub(r"\s+", "", s)
    if not s or s in ("-", "--"):
        return Decimal("0.00")
    return to_decimal(s)


def _detect_fy_and_period(full_text: str) -> Tuple[Optional[str], Optional[str]]:
    fy_match = re.search(r"Financial\s+year\s+([0-9]{4}-[0-9]{2})", full_text, re.IGNORECASE)
    if not fy_match:
        fy_match = re.search(r"Year\s+([0-9]{4}-[0-9]{2})", full_text, re.IGNORECASE)
    fy = fy_match.group(1) if fy_match else None

    tp_match = re.search(
        r"(?:Tax\s+period|Period|Month)\s+([A-Za-z]+|\d{2}[-/]\d{4}|\d{6})",
        full_text,
        re.IGNORECASE,
    )
    detected_period: Optional[str] = None
    if tp_match:
        raw_tp = tp_match.group(1).strip()
        norm = normalize_tax_period(raw_tp)
        if norm:
            detected_period = norm
        else:
            mm = MONTH_NAME_TO_MM.get(raw_tp.lower())
            if mm and fy:
                start_year = int(fy.split("-")[0])
                year = start_year + 1 if int(mm) <= 3 else start_year
                detected_period = f"{mm}{year}"
    return fy, detected_period


def _detect_gstin_from_text(full_text: str) -> Optional[str]:
    m = re.search(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b", full_text.upper())
    return normalize_gstin(m.group(1)) if m else None


def _identify_gstr1_section(desc: str) -> Optional[str]:
    d = desc.lower()
    if d.startswith("4a ") or d.startswith("4a-"):
        return "4A"
    if d.startswith("4b ") or d.startswith("4b-"):
        return "4B"
    if re.match(r"^5\s*[-–]", d):
        return "5A"
    if d.startswith("6a ") or d.startswith("6a-") or d.startswith("6a –") or d.startswith("6a–"):
        return "6A"
    if d.startswith("6b ") or d.startswith("6b-") or d.startswith("6b –") or d.startswith("6b–"):
        return "6B"
    if d.startswith("6c ") or d.startswith("6c-") or d.startswith("6c –") or d.startswith("6c–"):
        return "6C"
    if re.match(r"^7\s*[-–]", d):
        return "7"
    if re.match(r"^8\s*[-–]", d):
        return "8"
    if d.startswith("9a ") or d.startswith("9a-") or d.startswith("9a –"):
        return "9A"
    if d.startswith("9b ") or d.startswith("9b-") or d.startswith("9b –"):
        return "9B"
    if d.startswith("9c ") or d.startswith("9c-") or d.startswith("9c –"):
        return "9C"
    if re.match(r"^10\s*[-–]", d):
        return "10"
    if d.startswith("11a(1)") or d.startswith("11a(2)"):
        return "11A"
    if d.startswith("11b(1)") or d.startswith("11b(2)"):
        return "11B"
    if d.startswith("11a ") or d.startswith("11b "):
        return "11_AMD"
    if re.match(r"^12\s*[-–]", d):
        return "12_SKIP"
    if re.match(r"^13\s*[-–]", d):
        return "13_SKIP"
    if re.match(r"^14\s*[-–]", d):
        return "14"
    if d.startswith("14a "):
        return "14A"
    return None


def parse_pdf_return(
    pdf_bytes: bytes, return_type: str
) -> Tuple[Optional[str], Optional[str], List[Tuple[str, int, str, Dict[str, Any]]]]:
    if return_type not in ("GSTR1", "GSTR3B"):
        raise ValueError(
            f"PDF upload is supported for GSTR-1 and GSTR-3B portal summary PDFs. "
            f"For {return_type}, please upload .json, .xlsx, or .csv (or a .zip containing them)."
        )

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        if not pdf.pages:
            raise ValueError("Uploaded PDF has no pages")
        page_texts = [(p.extract_text() or "") for p in pdf.pages]
        full_text = "\n".join(page_texts)
        if not full_text.strip():
            raise ValueError(
                "PDF contains no extractable text (possibly a scanned image PDF). "
                "Please upload a digital GST Portal PDF, JSON, XLSX, or CSV."
            )

        detected_gstin = _detect_gstin_from_text(full_text)
        _fy, detected_period = _detect_fy_and_period(full_text)

        if return_type == "GSTR1":
            if "GSTR-1" not in full_text.upper() and "GSTR1" not in full_text.upper():
                raise ValueError("Uploaded PDF does not appear to be a FORM GSTR-1 portal summary PDF")
            rows = _extract_gstr1_pdf_rows(pdf)
            return detected_gstin, detected_period, rows

        if "GSTR-3B" not in full_text.upper() and "GSTR3B" not in full_text.upper():
            raise ValueError("Uploaded PDF does not appear to be a FORM GSTR-3B portal summary PDF")
        rows = _extract_gstr3b_pdf_rows(pdf)
        return detected_gstin, detected_period, rows


def _extract_gstr1_pdf_rows(pdf: pdfplumber.PDF) -> List[Tuple[str, int, str, Dict[str, Any]]]:
    rows: List[Tuple[str, int, str, Dict[str, Any]]] = []
    current_section: Optional[str] = None
    in_9b_cdnur = False
    row_seq = 0

    for page_idx, page in enumerate(pdf.pages, start=1):
        sheet_label = f"PDF_Page_{page_idx}"
        tables = page.extract_tables() or page.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text"}) or []
        for table in tables:
            for raw_row in table:
                cells = [_clean_cell(c) for c in (raw_row or [])]
                if not any(cells):
                    continue
                desc = cells[0]
                if not desc or desc.lower() == "description":
                    continue

                sec = _identify_gstr1_section(desc)
                if sec:
                    current_section = sec
                    in_9b_cdnur = "cdnur" in desc.lower()
                    continue

                if not current_section or current_section.endswith("_SKIP"):
                    continue

                # Determine numeric column positions (Portal GSTR-1 summary has 8 columns: Desc, Count, Type, Val, IGST, CGST, SGST, Cess)
                if len(cells) < 5:
                    continue
                val = _parse_money_cell(cells[3] if len(cells) > 3 else "")
                igst = _parse_money_cell(cells[4] if len(cells) > 4 else "")
                cgst = _parse_money_cell(cells[5] if len(cells) > 5 else "")
                sgst = _parse_money_cell(cells[6] if len(cells) > 6 else "")
                cess = _parse_money_cell(cells[7] if len(cells) > 7 else "")

                dlow = desc.lower()

                if current_section in ("4A", "4B", "5A", "6A", "6B", "6C", "7", "11A", "11B", "14"):
                    if dlow.startswith("total"):
                        row_seq += 1
                        rows.append(
                            (
                                sheet_label,
                                row_seq,
                                current_section,
                                {
                                    "return_table": current_section,
                                    "supply_type": current_section,
                                    "doc_type": "SUMMARY",
                                    "is_reverse_charge": current_section == "4B",
                                    "is_amendment": False,
                                    "taxable_value": str(val),
                                    "igst": str(igst),
                                    "cgst": str(cgst),
                                    "sgst": str(sgst),
                                    "cess": str(cess),
                                },
                            )
                        )
                elif current_section == "8":
                    if dlow in ("- nil", "nil"):
                        row_seq += 1
                        rows.append((sheet_label, row_seq, "8_NIL", {"return_table": "8_NIL", "supply_type": "NIL", "doc_type": "SUMMARY", "nil_exempt_non_gst": str(val)}))
                    elif dlow in ("- exempted", "exempted"):
                        row_seq += 1
                        rows.append((sheet_label, row_seq, "8_EXEMPT", {"return_table": "8_EXEMPT", "supply_type": "EXEMPT", "doc_type": "SUMMARY", "nil_exempt_non_gst": str(val)}))
                    elif dlow in ("- non-gst", "non-gst"):
                        row_seq += 1
                        rows.append((sheet_label, row_seq, "8_NONGST", {"return_table": "8_NONGST", "supply_type": "NON_GST", "doc_type": "SUMMARY", "nil_exempt_non_gst": str(val)}))
                elif current_section in ("9A", "9C", "10", "14A", "11_AMD"):
                    if "net differential" in dlow or (current_section == "11_AMD" and dlow.startswith("total")):
                        mapped_rt = "9A" if current_section in ("9A", "10", "14A") else "9C"
                        row_seq += 1
                        rows.append(
                            (
                                sheet_label,
                                row_seq,
                                mapped_rt,
                                {
                                    "return_table": mapped_rt,
                                    "supply_type": f"AMEND_{current_section}",
                                    "doc_type": "AMEND_SUMMARY",
                                    "is_amendment": True,
                                    "taxable_value": str(val),
                                    "igst": str(igst),
                                    "cgst": str(cgst),
                                    "sgst": str(sgst),
                                    "cess": str(cess),
                                },
                            )
                        )
                elif current_section == "9B":
                    if "total - net off" in dlow or (in_9b_cdnur and dlow.startswith("total")):
                        row_seq += 1
                        rows.append(
                            (
                                sheet_label,
                                row_seq,
                                "9B",
                                {
                                    "return_table": "9B",
                                    "supply_type": "CDNUR" if in_9b_cdnur else "CDNR",
                                    "doc_type": "SUMMARY",
                                    "is_amendment": False,
                                    "taxable_value": str(val),
                                    "igst": str(igst),
                                    "cgst": str(cgst),
                                    "sgst": str(sgst),
                                    "cess": str(cess),
                                },
                            )
                        )

    if not rows:
        raise ValueError("Could not locate GSTR-1 summary table rows inside the PDF")
    return rows


def _extract_gstr3b_pdf_rows(pdf: pdfplumber.PDF) -> List[Tuple[str, int, str, Dict[str, Any]]]:
    rows: List[Tuple[str, int, str, Dict[str, Any]]] = []
    row_seq = 0
    for page_idx, page in enumerate(pdf.pages, start=1):
        sheet_label = f"PDF_Page_{page_idx}"
        tables = page.extract_tables() or page.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text"}) or []
        for table in tables:
            for raw_row in table:
                cells = [_clean_cell(c) for c in (raw_row or [])]
                if len(cells) < 5 or not any(cells):
                    continue
                desc = cells[0]
                dlow = desc.lower()
                tcode: Optional[str] = None
                if "(a) outward taxable supplies (other than zero rated" in dlow:
                    tcode = "3.1(a)"
                elif "(b) outward taxable supplies (zero rated" in dlow:
                    tcode = "3.1(b)"
                elif "(c) other outward supplies" in dlow:
                    tcode = "3.1(c)"
                elif "(d) inward supplies (liable to reverse charge" in dlow:
                    tcode = "3.1(d)"
                elif "(e) non-gst outward supplies" in dlow:
                    tcode = "3.1(e)"
                elif "(1) import of goods" in dlow:
                    tcode = "4(A)(1)"
                elif "(2) import of services" in dlow:
                    tcode = "4(A)(2)"
                elif "(3) inward supplies liable to reverse charge" in dlow:
                    tcode = "4(A)(3)"
                elif "(4) inward supplies from isd" in dlow:
                    tcode = "4(A)(4)"
                elif "(5) all other itc" in dlow:
                    tcode = "4(A)(5)"
                elif "as per rules 38, 42" in dlow or "as per rules 42 & 43" in dlow:
                    tcode = "4(B)(1)"
                elif dlow.startswith("(2) others") and "ineligible" not in dlow:
                    tcode = "4(B)(2)"
                elif "net itc available" in dlow:
                    tcode = "4(C)"

                if tcode:
                    row_seq += 1
                    if tcode.startswith("3.1"):
                        rows.append(
                            (
                                sheet_label,
                                row_seq,
                                tcode,
                                {
                                    "return_table": tcode,
                                    "description": desc,
                                    "taxable_value": str(_parse_money_cell(cells[1])),
                                    "igst": str(_parse_money_cell(cells[2])),
                                    "cgst": str(_parse_money_cell(cells[3])),
                                    "sgst": str(_parse_money_cell(cells[4])),
                                    "cess": str(_parse_money_cell(cells[5] if len(cells) > 5 else "0")),
                                },
                            )
                        )
                    else:
                        rows.append(
                            (
                                sheet_label,
                                row_seq,
                                tcode,
                                {
                                    "return_table": tcode,
                                    "description": desc,
                                    "taxable_value": "0.00",
                                    "igst": str(_parse_money_cell(cells[1])),
                                    "cgst": str(_parse_money_cell(cells[2])),
                                    "sgst": str(_parse_money_cell(cells[3])),
                                    "cess": str(_parse_money_cell(cells[4])),
                                },
                            )
                        )
    if not rows:
        raise ValueError("Could not locate GSTR-3B summary tables (3.1 / 4) inside the PDF")
    return rows
