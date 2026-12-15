import io
import json
import math
import re
import zipfile
from datetime import date, datetime, time as dt_time
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
import pandas as pd
from sqlalchemy.orm import Session

from app.core.decimal_utils import ZERO, quantize_amount, to_decimal
from app.models.client import ClientGstin
from app.models.normalized import (
    NormalizedGstr1Record,
    NormalizedGstr2bRecord,
    NormalizedGstr3bRecord,
    NormalizedPurchaseRecord,
)
from app.models.rules import MappingProfile
from app.models.uploads import RawFilePayload, UploadedFile
from app.services.file_storage import save_client_file
from app.services.gst_validator import period_to_fy, validate_gstin, validate_tax_period
from app.services.normalizer import (
    normalize_doc_type,
    normalize_gstin,
    normalize_invoice_number,
    normalize_supply_category,
    parse_date,
)
from app.services.rule_engine import DEFAULT_PR_COLUMN_MAP


def _clean_col(col: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(col).strip().lower()).strip("_")


def _clean_invoice_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return ""
        return str(int(value)) if value.is_integer() else str(value)
    s = _clean_cell_str(value)
    return s or ""


_HEADER_DETECT_TOKENS = {
    "invoice_number", "invoice_no", "supplier_invoice_no", "supplier_inv_no", "inv_no", "bill_no",
    "gstin", "gstin_uin", "supplier_gstin", "gstin_of_supplier", "counterparty_gstin",
    "taxable_value", "taxable_amt", "taxable_amount", "assessable_value", "value",
    "igst", "cgst", "sgst", "cess", "integrated_tax", "central_tax", "state_tax",
    "input_tax_credit_cgst", "input_tax_credit_sgst", "input_tax_credit_igst_eligible",
    "invoice_date", "supplier_invoice_date", "date", "voucher_no", "voucher_type",
    "particulars", "supplier", "supplier_name", "table_code",
}


def _dedup_headers(raw_row: tuple | list) -> List[str]:
    counts: Dict[str, int] = {}
    out: List[str] = []
    for idx, cell in enumerate(raw_row):
        txt = _clean_cell_str(cell)
        base = txt if txt else f"col_{idx}"
        n = counts.get(base, 0) + 1
        counts[base] = n
        out.append(base if n == 1 else f"{base}__{n}")
    return out


def _find_header_row_index(rows: List[tuple]) -> int:
    best_idx = 0
    best_score = 0
    for idx, row in enumerate(rows[:25]):
        cleaned = [_clean_col(c) for c in row if _clean_cell_str(c) is not None]
        if len(cleaned) < 3:
            continue
        score = sum(1 for tok in cleaned if tok in _HEADER_DETECT_TOKENS)
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx if best_score >= 2 else 0


def _clean_cell_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    s = str(value).strip()
    return None if not s or s.lower() in ("nan", "none", "nat", "null") else s


def _json_safe_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (datetime, date, dt_time)):
        try:
            if pd.isna(val):
                return None
        except Exception:
            pass
        return val.isoformat()
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, float):
        return None if (math.isnan(val) or math.isinf(val)) else val
    try:
        if pd.isna(val):
            return None
    except Exception:
        pass
    if hasattr(val, "item"):
        return _json_safe_value(val.item())
    if isinstance(val, dict):
        return {str(k): _json_safe_value(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_json_safe_value(v) for v in val]
    return val


def _raw_df_payload(df: pd.DataFrame, max_rows: int = 500) -> dict:
    cols = [str(c) for c in df.columns]
    raw_rows = df.head(max_rows).to_dict(orient="records")
    return {
        "columns": cols,
        "rows": [{str(k): _json_safe_value(v) for k, v in row.items()} for row in raw_rows],
    }


def _resolve_columns(df: pd.DataFrame, col_map: Dict[str, List[str]]) -> Dict[str, str]:
    normalized_headers = {_clean_col(c): c for c in df.columns}
    resolved: Dict[str, str] = {}
    for canonical, aliases in col_map.items():
        for alias in aliases:
            key = _clean_col(alias)
            if key in normalized_headers:
                resolved[canonical] = normalized_headers[key]
                break
    return resolved


def _sum_items(items: List[dict]) -> Tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    txval = igst = cgst = sgst = cess = ZERO
    for itm in items or []:
        det = itm.get("itm_det", itm) if isinstance(itm, dict) else {}
        txval += to_decimal(det.get("txval", 0))
        igst += to_decimal(det.get("iamt", det.get("igst", 0)))
        cgst += to_decimal(det.get("camt", det.get("cgst", 0)))
        sgst += to_decimal(det.get("samt", det.get("sgst", 0)))
        cess += to_decimal(det.get("csamt", det.get("cess", 0)))
    return (
        quantize_amount(txval),
        quantize_amount(igst),
        quantize_amount(cgst),
        quantize_amount(sgst),
        quantize_amount(cess),
    )


def _check_duplicate_upload(
    db: Session,
    client_id: int,
    gstin_id: int,
    return_type: str,
    tax_period: str,
    sha256_hash: str,
) -> Optional[UploadedFile]:
    return (
        db.query(UploadedFile)
        .filter(
            UploadedFile.client_id == client_id,
            UploadedFile.gstin_id == gstin_id,
            UploadedFile.return_type == return_type,
            UploadedFile.tax_period == tax_period,
            UploadedFile.sha256_hash == sha256_hash,
            UploadedFile.status == "PARSED",
        )
        .first()
    )


def _validate_portal_header(
    payload: dict,
    expected_gstin: str,
    expected_period: str,
    errors: List[str],
    logs: List[str],
    allowed_periods: Optional[List[str]] = None,
) -> str:
    root = payload.get("data", payload) if isinstance(payload, dict) else {}
    file_gstin = normalize_gstin(root.get("gstin") or payload.get("gstin"))
    file_fp = str(
        root.get("fp") or root.get("rtnprd") or root.get("ret_period")
        or payload.get("fp") or payload.get("rtnprd") or payload.get("ret_period") or ""
    ).strip()

    if file_gstin:
        if file_gstin != expected_gstin:
            errors.append(
                f"GSTIN mismatch: file belongs to '{file_gstin}', selected client GSTIN is '{expected_gstin}'."
            )
        else:
            logs.append(f"Validated portal GSTIN header: {file_gstin}")
    else:
        logs.append("Portal GSTIN header absent in JSON; attributed to selected GSTIN after structural check.")

    valid_periods = set(allowed_periods or [expected_period])
    if file_fp:
        if file_fp not in valid_periods:
            expected_label = expected_period if len(valid_periods) == 1 else ", ".join(allowed_periods or [expected_period])
            errors.append(
                f"Tax period mismatch: file period is '{file_fp}', selected tax period is '{expected_label}'."
            )
        else:
            logs.append(f"Validated tax period header: {file_fp}")
            return file_fp
    return expected_period


def _read_tabular(content: bytes, file_format: str) -> List[Tuple[str, pd.DataFrame]]:
    if file_format == "CSV":
        df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)
        df.attrs["header_row_num"] = 1
        df.attrs["banner_text"] = ""
        return [("CSV", df)]
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    sheets: List[Tuple[str, pd.DataFrame]] = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header_idx = _find_header_row_index(rows)
        banner_parts = [
            txt
            for r in rows[: max(header_idx, 1)]
            for cell in r
            if (txt := _clean_cell_str(cell))
        ]
        headers = _dedup_headers(rows[header_idx])
        data_rows = rows[header_idx + 1 :]
        df = pd.DataFrame(data_rows, columns=headers)
        df = df.dropna(how="all")
        if not df.empty:
            df.attrs["header_row_num"] = header_idx + 1
            df.attrs["banner_text"] = " ".join(banner_parts[:20]).lower()
            sheets.append((sheet_name, df))
    return sheets


def _parse_gstr1_json(
    db: Session,
    upload: UploadedFile,
    payload: dict,
    logs: List[str],
) -> int:
    db.add(
        RawFilePayload(
            uploaded_file_id=upload.id,
            client_id=upload.client_id,
            sheet_or_section="GSTR1_JSON_ROOT",
            raw_json=payload,
        )
    )
    count = 0

    def add_rec(**kwargs) -> None:
        nonlocal count
        db.add(
            NormalizedGstr1Record(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                gstin_id=upload.gstin_id,
                tax_period=upload.tax_period,
                **kwargs,
            )
        )
        count += 1

    # B2B & B2BA
    for sec_key, table_code, is_amend in [("b2b", "4A/4B", False), ("b2ba", "9A", True)]:
        for c_idx, party in enumerate(payload.get(sec_key, []) or []):
            ctin = normalize_gstin(party.get("ctin"))
            cname = party.get("cname")
            for i_idx, inv in enumerate(party.get("inv", []) or []):
                txval, igst, cgst, sgst, cess = _sum_items(inv.get("itms", []))
                if txval == ZERO and "val" in inv and not inv.get("itms"):
                    txval = quantize_amount(inv.get("val", 0))
                rchrg = str(inv.get("rchrg", "N")).upper() == "Y"
                sec_type = "B2BA" if is_amend else ("RCM" if rchrg else "B2B")
                inv_no = str(inv.get("inum", ""))
                add_rec(
                    table_code=table_code,
                    section_type=sec_type,
                    is_amendment=is_amend,
                    original_period=str(inv.get("opd") or inv.get("oidt_period") or "")[:6] or None,
                    original_invoice_no=inv.get("oinum"),
                    counterparty_gstin=ctin,
                    counterparty_name=cname,
                    invoice_number=inv_no,
                    invoice_number_norm=normalize_invoice_number(inv_no),
                    invoice_date=parse_date(inv.get("idt")),
                    place_of_supply=str(inv.get("pos") or "")[:16] or None,
                    reverse_charge=rchrg,
                    note_type=None,
                    taxable_value=txval,
                    igst=igst,
                    cgst=cgst,
                    sgst=sgst,
                    cess=cess,
                    source_ref_json={
                        "file_id": upload.id,
                        "filename": upload.original_filename,
                        "table": table_code,
                        "json_path": f"{sec_key}[{c_idx}].inv[{i_idx}]",
                    },
                )

    # B2CL
    for p_idx, block in enumerate(payload.get("b2cl", []) or []):
        pos = str(block.get("pos") or "")[:16] or None
        for i_idx, inv in enumerate(block.get("inv", []) or []):
            txval, igst, cgst, sgst, cess = _sum_items(inv.get("itms", []))
            inv_no = str(inv.get("inum", ""))
            add_rec(
                table_code="5",
                section_type="B2CL",
                is_amendment=False,
                counterparty_gstin=None,
                invoice_number=inv_no,
                invoice_number_norm=normalize_invoice_number(inv_no),
                invoice_date=parse_date(inv.get("idt")),
                place_of_supply=pos,
                reverse_charge=False,
                taxable_value=txval,
                igst=igst,
                cgst=cgst,
                sgst=sgst,
                cess=cess,
                source_ref_json={"file_id": upload.id, "table": "5", "json_path": f"b2cl[{p_idx}].inv[{i_idx}]"},
            )

    # B2CS
    for idx, row in enumerate(payload.get("b2cs", []) or []):
        txval = quantize_amount(row.get("txval", 0))
        igst = quantize_amount(row.get("iamt", 0))
        cgst = quantize_amount(row.get("camt", 0))
        sgst = quantize_amount(row.get("samt", 0))
        cess = quantize_amount(row.get("csamt", 0))
        add_rec(
            table_code="7",
            section_type="B2CS",
            is_amendment=False,
            place_of_supply=str(row.get("pos") or "")[:16] or None,
            reverse_charge=False,
            taxable_value=txval,
            igst=igst,
            cgst=cgst,
            sgst=sgst,
            cess=cess,
            source_ref_json={"file_id": upload.id, "table": "7", "json_path": f"b2cs[{idx}]"},
        )

    # EXP / EXPA (Zero-Rated)
    for sec_key, table_code, is_amend in [("exp", "6A", False), ("expa", "9A", True)]:
        for e_idx, block in enumerate(payload.get(sec_key, []) or []):
            for i_idx, inv in enumerate(block.get("inv", []) or []):
                txval, igst, cgst, sgst, cess = _sum_items(inv.get("itms", []))
                inv_no = str(inv.get("inum", ""))
                add_rec(
                    table_code=table_code,
                    section_type="EXPA" if is_amend else "EXP",
                    is_amendment=is_amend,
                    original_invoice_no=inv.get("oinum"),
                    invoice_number=inv_no,
                    invoice_number_norm=normalize_invoice_number(inv_no),
                    invoice_date=parse_date(inv.get("idt")),
                    taxable_value=txval,
                    igst=igst,
                    cgst=cgst,
                    sgst=sgst,
                    cess=cess,
                    source_ref_json={"file_id": upload.id, "table": table_code, "json_path": f"{sec_key}[{e_idx}].inv[{i_idx}]"},
                )

    # CDNR / CDNRA (Credit/Debit notes: Credit notes reduce outward liability)
    for sec_key, table_code, is_amend in [("cdnr", "9B", False), ("cdnra", "9C", True)]:
        for p_idx, party in enumerate(payload.get(sec_key, []) or []):
            ctin = normalize_gstin(party.get("ctin"))
            for n_idx, nt in enumerate(party.get("nt", []) or []):
                txval, igst, cgst, sgst, cess = _sum_items(nt.get("itms", []))
                ntty = str(nt.get("ntty", "C")).upper()
                sign = Decimal("-1") if ntty == "C" else Decimal("1")
                note_no = str(nt.get("nt_num", ""))
                add_rec(
                    table_code=table_code,
                    section_type="CDNRA" if is_amend else "CDNR",
                    is_amendment=is_amend,
                    original_period=str(nt.get("opd") or "")[:6] or None,
                    original_invoice_no=nt.get("ont_num"),
                    counterparty_gstin=ctin,
                    invoice_number=note_no,
                    invoice_number_norm=normalize_invoice_number(note_no),
                    invoice_date=parse_date(nt.get("nt_dt")),
                    note_type=ntty,
                    reverse_charge=str(nt.get("rchrg", "N")).upper() == "Y",
                    taxable_value=quantize_amount(txval * sign),
                    igst=quantize_amount(igst * sign),
                    cgst=quantize_amount(cgst * sign),
                    sgst=quantize_amount(sgst * sign),
                    cess=quantize_amount(cess * sign),
                    source_ref_json={"file_id": upload.id, "table": table_code, "json_path": f"{sec_key}[{p_idx}].nt[{n_idx}]"},
                )

    # NIL / Exempt / Non-GST (Table 8)
    nil_block = payload.get("nil") or {}
    for idx, inv in enumerate(nil_block.get("inv", []) or []):
        nil_amt = quantize_amount(inv.get("nil_amt", 0))
        expt_amt = quantize_amount(inv.get("expt_amt", 0))
        nongst_amt = quantize_amount(inv.get("ngsup_amt", 0))
        if nil_amt + expt_amt != ZERO:
            add_rec(
                table_code="8",
                section_type="NIL_EXEMPT",
                taxable_value=nil_amt + expt_amt,
                source_ref_json={"file_id": upload.id, "table": "8", "json_path": f"nil.inv[{idx}]"},
            )
        if nongst_amt != ZERO:
            add_rec(
                table_code="8",
                section_type="NON_GST",
                taxable_value=nongst_amt,
                source_ref_json={"file_id": upload.id, "table": "8", "json_path": f"nil.inv[{idx}].ngsup_amt"},
            )

    logs.append(f"Parsed {count} normalized GSTR-1 records from GSTN JSON.")
    return count


def _parse_gstr3b_json(
    db: Session,
    upload: UploadedFile,
    payload: dict,
    logs: List[str],
) -> int:
    db.add(
        RawFilePayload(
            uploaded_file_id=upload.id,
            client_id=upload.client_id,
            sheet_or_section="GSTR3B_JSON_ROOT",
            raw_json=payload,
        )
    )
    sup = payload.get("sup_details", {}) or {}
    itc_elg = payload.get("itc_elg", {}) or {}
    count = 0

    sup_map = [
        ("osup_det", "3.1(a)", "Outward taxable supplies (other than zero rated, nil rated and exempted)"),
        ("osup_zero", "3.1(b)", "Outward taxable supplies (zero rated)"),
        ("osup_nil_exmp", "3.1(c)", "Other outward supplies (Nil rated, exempted)"),
        ("isup_rev", "3.1(d)", "Inward supplies (liable to reverse charge)"),
        ("osup_nongst", "3.1(e)", "Non-GST outward supplies"),
    ]
    for key, tcode, desc in sup_map:
        row = sup.get(key)
        if isinstance(row, dict):
            db.add(
                NormalizedGstr3bRecord(
                    uploaded_file_id=upload.id,
                    client_id=upload.client_id,
                    gstin_id=upload.gstin_id,
                    tax_period=upload.tax_period,
                    table_code=tcode,
                    description=desc,
                    taxable_value=quantize_amount(row.get("txval", 0)),
                    igst=quantize_amount(row.get("iamt", 0)),
                    cgst=quantize_amount(row.get("camt", 0)),
                    sgst=quantize_amount(row.get("samt", 0)),
                    cess=quantize_amount(row.get("csamt", 0)),
                    source_ref_json={"file_id": upload.id, "table": tcode, "json_path": f"sup_details.{key}"},
                )
            )
            count += 1

    # ITC Available 4(A)
    avl_map = {
        "IMPG": ("4(A)(1)", "Import of goods"),
        "IMPS": ("4(A)(2)", "Import of services"),
        "ISRC": ("4(A)(3)", "Inward supplies liable to reverse charge"),
        "ISD": ("4(A)(4)", "Inward supplies from ISD"),
        "OTH": ("4(A)(5)", "All other ITC"),
    }
    for idx, item in enumerate(itc_elg.get("itc_avl", []) or []):
        ty = str(item.get("ty", "OTH")).upper()
        tcode, desc = avl_map.get(ty, (f"4(A)({ty})", f"ITC Available ({ty})"))
        db.add(
            NormalizedGstr3bRecord(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                gstin_id=upload.gstin_id,
                tax_period=upload.tax_period,
                table_code=tcode,
                description=desc,
                taxable_value=ZERO,
                igst=quantize_amount(item.get("iamt", 0)),
                cgst=quantize_amount(item.get("camt", 0)),
                sgst=quantize_amount(item.get("samt", 0)),
                cess=quantize_amount(item.get("csamt", 0)),
                source_ref_json={"file_id": upload.id, "table": tcode, "json_path": f"itc_elg.itc_avl[{idx}]"},
            )
        )
        count += 1

    # ITC Reversed 4(B)
    rev_map = {
        "RUL": ("4(B)(1)", "ITC Reversed as per Rules 38, 42 & 43 of CGST Rules and sec 17(5)"),
        "OTH": ("4(B)(2)", "ITC Reversed - Others (Rule 37 / Credit Notes / Reversals)"),
    }
    for idx, item in enumerate(itc_elg.get("itc_rev", []) or []):
        ty = str(item.get("ty", "OTH")).upper()
        tcode, desc = rev_map.get(ty, (f"4(B)({ty})", f"ITC Reversed ({ty})"))
        db.add(
            NormalizedGstr3bRecord(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                gstin_id=upload.gstin_id,
                tax_period=upload.tax_period,
                table_code=tcode,
                description=desc,
                taxable_value=ZERO,
                igst=quantize_amount(item.get("iamt", 0)),
                cgst=quantize_amount(item.get("camt", 0)),
                sgst=quantize_amount(item.get("samt", 0)),
                cess=quantize_amount(item.get("csamt", 0)),
                source_ref_json={"file_id": upload.id, "table": tcode, "json_path": f"itc_elg.itc_rev[{idx}]"},
            )
        )
        count += 1

    # Net ITC 4(C)
    net_itc = itc_elg.get("itc_net")
    if isinstance(net_itc, dict):
        db.add(
            NormalizedGstr3bRecord(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                gstin_id=upload.gstin_id,
                tax_period=upload.tax_period,
                table_code="4(C)",
                description="Net ITC Available (A) - (B)",
                taxable_value=ZERO,
                igst=quantize_amount(net_itc.get("iamt", 0)),
                cgst=quantize_amount(net_itc.get("camt", 0)),
                sgst=quantize_amount(net_itc.get("samt", 0)),
                cess=quantize_amount(net_itc.get("csamt", 0)),
                source_ref_json={"file_id": upload.id, "table": "4(C)", "json_path": "itc_elg.itc_net"},
            )
        )
        count += 1

    # Ineligible ITC 4(D)
    for idx, item in enumerate(itc_elg.get("itc_inelg", []) or []):
        ty = str(item.get("ty", "OTH")).upper()
        tcode = "4(D)(1)" if ty == "RUL" else "4(D)(2)"
        desc = "ITC Reclaimed under Sec 17(5) / Rule 37" if ty == "RUL" else "Ineligible ITC u/s 16(4) / POS restricted"
        db.add(
            NormalizedGstr3bRecord(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                gstin_id=upload.gstin_id,
                tax_period=upload.tax_period,
                table_code=tcode,
                description=desc,
                taxable_value=ZERO,
                igst=quantize_amount(item.get("iamt", 0)),
                cgst=quantize_amount(item.get("camt", 0)),
                sgst=quantize_amount(item.get("samt", 0)),
                cess=quantize_amount(item.get("csamt", 0)),
                source_ref_json={"file_id": upload.id, "table": tcode, "json_path": f"itc_elg.itc_inelg[{idx}]"},
            )
        )
        count += 1

    logs.append(f"Parsed {count} normalized GSTR-3B table records from GSTN JSON.")
    return count


def _parse_gstr2b_json(
    db: Session,
    upload: UploadedFile,
    payload: dict,
    logs: List[str],
) -> int:
    db.add(
        RawFilePayload(
            uploaded_file_id=upload.id,
            client_id=upload.client_id,
            sheet_or_section="GSTR2B_JSON_ROOT",
            raw_json=payload,
        )
    )
    data = payload.get("data", payload)
    docdata = data.get("docdata", data)
    seen_keys = set()
    count = 0

    def record_2b(
        *,
        table_code: str,
        section_type: str,
        is_amend: bool,
        supplier_gstin: Optional[str],
        supplier_name: Optional[str],
        inv_no: str,
        inv_date,
        note_type: Optional[str],
        itc_avl: str,
        reason: Optional[str],
        pos: Optional[str],
        rchrg: bool,
        txval: Decimal,
        igst: Decimal,
        cgst: Decimal,
        sgst: Decimal,
        cess: Decimal,
        orig_period: Optional[str],
        orig_inv: Optional[str],
        json_path: str,
    ) -> None:
        nonlocal count
        inv_norm = normalize_invoice_number(inv_no)
        dup_key = (supplier_gstin or "", inv_norm, note_type or "INV")
        is_dup = dup_key in seen_keys
        seen_keys.add(dup_key)

        db.add(
            NormalizedGstr2bRecord(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                gstin_id=upload.gstin_id,
                tax_period=upload.tax_period,
                table_code=table_code,
                section_type=section_type,
                is_amendment=is_amend,
                original_period=orig_period,
                original_invoice_no=orig_inv,
                supplier_gstin=supplier_gstin,
                supplier_name=supplier_name,
                invoice_number=inv_no,
                invoice_number_norm=inv_norm,
                invoice_date=inv_date,
                invoice_type=note_type or "R",
                note_type=note_type,
                itc_availability=itc_avl,
                reason_ineligible=reason,
                place_of_supply=pos,
                reverse_charge=rchrg,
                taxable_value=txval,
                igst=igst,
                cgst=cgst,
                sgst=sgst,
                cess=cess,
                is_duplicate_in_file=is_dup,
                source_ref_json={"file_id": upload.id, "table": table_code, "json_path": json_path},
            )
        )
        count += 1

    # B2B & B2BA
    for sec_key, tcode, is_amend in [("b2b", "B2B", False), ("b2ba", "B2BA", True)]:
        for s_idx, sup in enumerate(docdata.get(sec_key, []) or []):
            sgstin = normalize_gstin(sup.get("ctin"))
            sname = sup.get("trdnm") or sup.get("cname")
            for i_idx, inv in enumerate(sup.get("inv", []) or []):
                txval = quantize_amount(inv.get("txval", 0))
                igst = quantize_amount(inv.get("igst", inv.get("iamt", 0)))
                cgst = quantize_amount(inv.get("cgst", inv.get("camt", 0)))
                sgst = quantize_amount(inv.get("sgst", inv.get("samt", 0)))
                cess = quantize_amount(inv.get("cess", inv.get("csamt", 0)))
                if inv.get("items"):
                    it_tx, it_i, it_c, it_s, it_cs = _sum_items(inv["items"])
                    if txval == ZERO:
                        txval, igst, cgst, sgst, cess = it_tx, it_i, it_c, it_s, it_cs
                record_2b(
                    table_code=tcode,
                    section_type=tcode,
                    is_amend=is_amend,
                    supplier_gstin=sgstin,
                    supplier_name=sname,
                    inv_no=str(inv.get("inum", "")),
                    inv_date=parse_date(inv.get("dt") or inv.get("idt")),
                    note_type=None,
                    itc_avl=str(inv.get("itcavl", "Y")).upper(),
                    reason=inv.get("rsn"),
                    pos=str(inv.get("pos") or "")[:16] or None,
                    rchrg=str(inv.get("rev", inv.get("rchrg", "N"))).upper() == "Y",
                    txval=txval,
                    igst=igst,
                    cgst=cgst,
                    sgst=sgst,
                    cess=cess,
                    orig_period=str(inv.get("opd") or "")[:6] or None,
                    orig_inv=inv.get("oinum"),
                    json_path=f"docdata.{sec_key}[{s_idx}].inv[{i_idx}]",
                )

    # CDNR & CDNRA
    for sec_key, tcode, is_amend in [("cdnr", "CDNR", False), ("cdnra", "CDNRA", True)]:
        for s_idx, sup in enumerate(docdata.get(sec_key, []) or []):
            sgstin = normalize_gstin(sup.get("ctin"))
            sname = sup.get("trdnm") or sup.get("cname")
            for n_idx, nt in enumerate(sup.get("nt", []) or []):
                ntty = str(nt.get("typ", nt.get("ntty", "C"))).upper()
                sign = Decimal("-1") if ntty == "C" else Decimal("1")
                txval = quantize_amount(to_decimal(nt.get("txval", 0)) * sign)
                igst = quantize_amount(to_decimal(nt.get("igst", nt.get("iamt", 0))) * sign)
                cgst = quantize_amount(to_decimal(nt.get("cgst", nt.get("camt", 0))) * sign)
                sgst = quantize_amount(to_decimal(nt.get("sgst", nt.get("samt", 0))) * sign)
                cess = quantize_amount(to_decimal(nt.get("cess", nt.get("csamt", 0))) * sign)
                record_2b(
                    table_code=tcode,
                    section_type=tcode,
                    is_amend=is_amend,
                    supplier_gstin=sgstin,
                    supplier_name=sname,
                    inv_no=str(nt.get("ntnum", nt.get("nt_num", ""))),
                    inv_date=parse_date(nt.get("dt") or nt.get("nt_dt")),
                    note_type=ntty,
                    itc_avl=str(nt.get("itcavl", "Y")).upper(),
                    reason=nt.get("rsn"),
                    pos=str(nt.get("pos") or "")[:16] or None,
                    rchrg=str(nt.get("rev", "N")).upper() == "Y",
                    txval=txval,
                    igst=igst,
                    cgst=cgst,
                    sgst=sgst,
                    cess=cess,
                    orig_period=str(nt.get("opd") or "")[:6] or None,
                    orig_inv=nt.get("ontnum"),
                    json_path=f"docdata.{sec_key}[{s_idx}].nt[{n_idx}]",
                )

    # IMPG (Import of Goods via Bill of Entry)
    for idx, imp in enumerate(docdata.get("impg", []) or []):
        boe = str(imp.get("boenum", imp.get("inum", "")))
        record_2b(
            table_code="IMPG",
            section_type="IMPG",
            is_amend=False,
            supplier_gstin=None,
            supplier_name=f"ICEGATE BOE {imp.get('portcd', '')}".strip(),
            inv_no=boe,
            inv_date=parse_date(imp.get("boedt")),
            note_type="IMPG",
            itc_avl="Y",
            reason=None,
            pos=None,
            rchrg=False,
            txval=quantize_amount(imp.get("txval", 0)),
            igst=quantize_amount(imp.get("igst", imp.get("iamt", 0))),
            cgst=ZERO,
            sgst=ZERO,
            cess=quantize_amount(imp.get("cess", imp.get("csamt", 0))),
            orig_period=None,
            orig_inv=None,
            json_path=f"docdata.impg[{idx}]",
        )

    logs.append(f"Parsed {count} normalized GSTR-2B records from GSTN JSON.")
    return count


def _parse_purchase_tabular(
    db: Session,
    upload: UploadedFile,
    content: bytes,
    file_format: str,
    col_map: Dict[str, List[str]],
    errors: List[str],
    logs: List[str],
) -> int:
    sheets = _read_tabular(content, file_format)
    if not sheets:
        errors.append("Uploaded tabular file has no readable rows.")
        return 0

    seen_keys = set()
    total_count = 0
    missing_col_notes: List[str] = []

    for sheet_name, df in sheets:
        banner = str(df.attrs.get("banner_text", "") or "").lower()
        if any(tag in banner for tag in ("gstr-2b", "gstr-1", "gstr-3b", "goods and services tax")):
            logs.append(f"Skipped sheet '{sheet_name}' (detected GST portal return layout inside Purchase Register workbook).")
            continue
        if sheet_name.strip().lower().startswith("copy") and total_count > 0:
            logs.append(f"Skipped secondary copy sheet '{sheet_name}' after parsing primary Purchase Register sheet.")
            continue

        db.add(
            RawFilePayload(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                sheet_or_section=f"PR_{sheet_name}",
                raw_json=_raw_df_payload(df, max_rows=500),
            )
        )
        resolved = _resolve_columns(df, col_map)
        if "invoice_number" not in resolved or "taxable_value" not in resolved:
            msg = (
                f"Sheet '{sheet_name}' missing required mapped columns (invoice_number, taxable_value). "
                f"Found columns: {list(df.columns)[:25]}"
            )
            missing_col_notes.append(msg)
            logs.append(msg)
            continue

        header_row_num = int(df.attrs.get("header_row_num", 1))
        fallback_date_col = resolved.get("invoice_date") or _resolve_columns(df, {"date": ["date", "voucher_date"]}).get("date")
        skipped_blank_inv = 0

        for idx, row in df.iterrows():
            row_num = header_row_num + 1 + int(idx)
            inv_no = _clean_invoice_str(row.get(resolved["invoice_number"]))
            if not inv_no:
                skipped_blank_inv += 1
                continue

            sgstin = normalize_gstin(row.get(resolved.get("supplier_gstin", ""))) if "supplier_gstin" in resolved else None
            if sgstin:
                ok_g, err_g, _, _ = validate_gstin(sgstin, verify_checksum=False)
                if not ok_g:
                    errors.append(f"Sheet '{sheet_name}' row {row_num}: {err_g}")

            doc_type = normalize_doc_type(row.get(resolved["doc_type"])) if "doc_type" in resolved else "INV"
            sign = Decimal("-1") if doc_type == "CR" else Decimal("1")

            raw_txval = to_decimal(row.get(resolved["taxable_value"]))
            raw_igst = to_decimal(row.get(resolved["igst"])) if "igst" in resolved else ZERO
            raw_cgst = to_decimal(row.get(resolved["cgst"])) if "cgst" in resolved else ZERO
            raw_sgst = to_decimal(row.get(resolved["sgst"])) if "sgst" in resolved else ZERO
            raw_cess = to_decimal(row.get(resolved["cess"])) if "cess" in resolved else ZERO

            # Preserve negative sign if already negative on credit note; apply -1 only if positive CN
            if doc_type == "CR" and raw_txval > ZERO:
                raw_txval *= sign
                raw_igst *= sign
                raw_cgst *= sign
                raw_sgst *= sign
                raw_cess *= sign

            inv_norm = normalize_invoice_number(inv_no)
            dup_key = (sgstin or "", inv_norm, doc_type)
            is_dup = dup_key in seen_keys
            seen_keys.add(dup_key)

            elig_raw = str(row.get(resolved["itc_eligibility_books"], "ELIGIBLE")).strip().upper() if "itc_eligibility_books" in resolved else "ELIGIBLE"
            if elig_raw not in ("ELIGIBLE", "INELIGIBLE", "BLOCKED", "PENDING"):
                elig_raw = "INELIGIBLE" if "INELIG" in elig_raw else ("BLOCKED" if "BLOCK" in elig_raw or "17" in elig_raw else "ELIGIBLE")

            pay_raw = str(row.get(resolved["payment_status"], "PAID")).strip().upper() if "payment_status" in resolved else "PAID"
            if pay_raw not in ("PAID", "UNPAID", "PARTIAL"):
                pay_raw = "UNPAID" if "UNPAID" in pay_raw or "PEND" in pay_raw else "PAID"

            rcm_raw = str(row.get(resolved["is_rcm"], "N")).strip().upper() if "is_rcm" in resolved else "N"
            is_rcm = rcm_raw in ("Y", "YES", "TRUE", "1")

            inv_date_val = parse_date(row.get(resolved["invoice_date"])) if "invoice_date" in resolved else None
            if inv_date_val is None and fallback_date_col:
                inv_date_val = parse_date(row.get(fallback_date_col))

            db.add(
                NormalizedPurchaseRecord(
                    uploaded_file_id=upload.id,
                    client_id=upload.client_id,
                    gstin_id=upload.gstin_id,
                    tax_period=upload.tax_period,
                    supplier_gstin=sgstin,
                    supplier_name=_clean_cell_str(row.get(resolved["supplier_name"])) if "supplier_name" in resolved else None,
                    invoice_number=inv_no,
                    invoice_number_norm=inv_norm,
                    invoice_date=inv_date_val,
                    voucher_no=_clean_cell_str(row.get(resolved["voucher_no"])) if "voucher_no" in resolved else None,
                    doc_type=doc_type,
                    supply_category=normalize_supply_category(row.get(resolved["supply_category"])) if "supply_category" in resolved else "INPUT",
                    itc_eligibility_books=elig_raw,
                    payment_status=pay_raw,
                    payment_due_date=parse_date(row.get(resolved["payment_due_date"])) if "payment_due_date" in resolved else None,
                    taxable_value=quantize_amount(raw_txval),
                    igst=quantize_amount(raw_igst),
                    cgst=quantize_amount(raw_cgst),
                    sgst=quantize_amount(raw_sgst),
                    cess=quantize_amount(raw_cess),
                    is_rcm=is_rcm,
                    is_duplicate_in_file=is_dup,
                    source_ref_json={"file_id": upload.id, "filename": upload.original_filename, "sheet": sheet_name, "row": row_num},
                )
            )
            total_count += 1

        if skipped_blank_inv:
            logs.append(f"Sheet '{sheet_name}': skipped {skipped_blank_inv} row(s) with blank invoice_number (summary/non-invoice rows).")

    if total_count == 0 and missing_col_notes:
        errors.extend(missing_col_notes)
    elif total_count == 0 and not errors:
        errors.append("No valid Purchase Register invoice rows were found in uploaded workbook.")

    logs.append(f"Parsed {total_count} normalized Purchase Register rows across {len(sheets)} sheet(s).")
    return total_count


def _parse_gstr3b_tabular(
    db: Session,
    upload: UploadedFile,
    content: bytes,
    file_format: str,
    errors: List[str],
    logs: List[str],
) -> int:
    sheets = _read_tabular(content, file_format)
    if not sheets:
        errors.append("No tabular data found in GSTR-3B file.")
        return 0
    count = 0
    for sheet_name, df in sheets:
        db.add(
            RawFilePayload(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                sheet_or_section=f"GSTR3B_{sheet_name}",
                raw_json=_raw_df_payload(df, max_rows=200),
            )
        )
        col_map = {
            "table_code": ["table_code", "table", "section"],
            "description": ["description", "particulars", "nature_of_supplies"],
            "taxable_value": ["taxable_value", "taxable_amt", "taxable"],
            "igst": ["igst", "integrated_tax"],
            "cgst": ["cgst", "central_tax"],
            "sgst": ["sgst", "state_tax"],
            "cess": ["cess"],
        }
        resolved = _resolve_columns(df, col_map)
        if "table_code" not in resolved:
            errors.append(f"Sheet '{sheet_name}' missing 'table_code' column for tabular GSTR-3B.")
            continue
        for idx, row in df.iterrows():
            tcode = str(row.get(resolved["table_code"], "")).strip()
            if not tcode:
                continue
            db.add(
                NormalizedGstr3bRecord(
                    uploaded_file_id=upload.id,
                    client_id=upload.client_id,
                    gstin_id=upload.gstin_id,
                    tax_period=upload.tax_period,
                    table_code=tcode,
                    description=str(row.get(resolved.get("description", ""), tcode)).strip() or tcode,
                    taxable_value=quantize_amount(row.get(resolved.get("taxable_value", ""), 0)),
                    igst=quantize_amount(row.get(resolved.get("igst", ""), 0)),
                    cgst=quantize_amount(row.get(resolved.get("cgst", ""), 0)),
                    sgst=quantize_amount(row.get(resolved.get("sgst", ""), 0)),
                    cess=quantize_amount(row.get(resolved.get("cess", ""), 0)),
                    source_ref_json={"file_id": upload.id, "sheet": sheet_name, "row": int(idx) + 2},
                )
            )
            count += 1
    logs.append(f"Parsed {count} GSTR-3B summary rows from tabular upload.")
    return count


def _parse_gstr1_or_2b_tabular(
    db: Session,
    upload: UploadedFile,
    return_type: str,
    content: bytes,
    file_format: str,
    errors: List[str],
    logs: List[str],
) -> int:
    sheets = _read_tabular(content, file_format)
    if not sheets:
        errors.append("No tabular data found in uploaded file.")
        return 0
    col_map = {
        "table_code": ["table_code", "table"],
        "section_type": ["section_type", "section", "type"],
        "gstin": ["counterparty_gstin", "supplier_gstin", "gstin", "ctin"],
        "name": ["counterparty_name", "supplier_name", "trade_name", "party_name"],
        "invoice_number": ["invoice_number", "invoice_no", "inv_no", "note_no"],
        "invoice_date": ["invoice_date", "inv_date", "date"],
        "taxable_value": ["taxable_value", "taxable_amt", "taxable"],
        "igst": ["igst", "iamt"],
        "cgst": ["cgst", "camt"],
        "sgst": ["sgst", "samt"],
        "cess": ["cess", "csamt"],
        "itc_availability": ["itc_availability", "itcavl"],
        "is_amendment": ["is_amendment", "amendment"],
        "original_period": ["original_period"],
        "note_type": ["note_type", "ntty"],
    }
    count = 0
    seen = set()
    for sheet_name, df in sheets:
        db.add(
            RawFilePayload(
                uploaded_file_id=upload.id,
                client_id=upload.client_id,
                sheet_or_section=f"{return_type}_{sheet_name}",
                raw_json=_raw_df_payload(df, max_rows=500),
            )
        )
        resolved = _resolve_columns(df, col_map)
        if "taxable_value" not in resolved:
            errors.append(f"Sheet '{sheet_name}' missing 'taxable_value' column.")
            continue
        for idx, row in df.iterrows():
            inv_no = str(row.get(resolved.get("invoice_number", ""), "")).strip()
            inv_norm = normalize_invoice_number(inv_no)
            gstin_val = normalize_gstin(row.get(resolved.get("gstin", ""))) if "gstin" in resolved else None
            sec = str(row.get(resolved.get("section_type", ""), "B2B")).strip().upper() or "B2B"
            tcode = str(row.get(resolved.get("table_code", ""), sec)).strip() or sec
            is_amend = str(row.get(resolved.get("is_amendment", ""), "false")).strip().lower() in ("true", "1", "yes", "y")
            nt = str(row.get(resolved.get("note_type", ""), "")).strip().upper() or None
            txval = quantize_amount(row.get(resolved["taxable_value"]))
            igst = quantize_amount(row.get(resolved.get("igst", ""), 0))
            cgst = quantize_amount(row.get(resolved.get("cgst", ""), 0))
            sgst = quantize_amount(row.get(resolved.get("sgst", ""), 0))
            cess = quantize_amount(row.get(resolved.get("cess", ""), 0))
            src = {"file_id": upload.id, "sheet": sheet_name, "row": int(idx) + 2, "table": tcode}

            if return_type == "GSTR1":
                db.add(
                    NormalizedGstr1Record(
                        uploaded_file_id=upload.id,
                        client_id=upload.client_id,
                        gstin_id=upload.gstin_id,
                        tax_period=upload.tax_period,
                        table_code=tcode,
                        section_type=sec,
                        is_amendment=is_amend,
                        original_period=str(row.get(resolved.get("original_period", ""), "")).strip()[:6] or None,
                        counterparty_gstin=gstin_val,
                        counterparty_name=str(row.get(resolved.get("name", ""), "")).strip() or None,
                        invoice_number=inv_no or None,
                        invoice_number_norm=inv_norm or None,
                        invoice_date=parse_date(row.get(resolved.get("invoice_date"))) if "invoice_date" in resolved else None,
                        note_type=nt,
                        taxable_value=txval,
                        igst=igst,
                        cgst=cgst,
                        sgst=sgst,
                        cess=cess,
                        source_ref_json=src,
                    )
                )
            else:
                dup_key = (gstin_val or "", inv_norm, nt or "INV")
                is_dup = dup_key in seen
                seen.add(dup_key)
                itc_avl = str(row.get(resolved.get("itc_availability", ""), "Y")).strip().upper() or "Y"
                db.add(
                    NormalizedGstr2bRecord(
                        uploaded_file_id=upload.id,
                        client_id=upload.client_id,
                        gstin_id=upload.gstin_id,
                        tax_period=upload.tax_period,
                        table_code=tcode,
                        section_type=sec,
                        is_amendment=is_amend,
                        original_period=str(row.get(resolved.get("original_period", ""), "")).strip()[:6] or None,
                        supplier_gstin=gstin_val,
                        supplier_name=str(row.get(resolved.get("name", ""), "")).strip() or None,
                        invoice_number=inv_no or f"ROW-{idx+2}",
                        invoice_number_norm=inv_norm or f"ROW{idx+2}",
                        invoice_date=parse_date(row.get(resolved.get("invoice_date"))) if "invoice_date" in resolved else None,
                        note_type=nt,
                        itc_availability=itc_avl,
                        taxable_value=txval,
                        igst=igst,
                        cgst=cgst,
                        sgst=sgst,
                        cess=cess,
                        is_duplicate_in_file=is_dup,
                        source_ref_json=src,
                    )
                )
            count += 1
    logs.append(f"Parsed {count} {return_type} rows from tabular upload.")
    return count


def _infer_return_type_from_name_or_json(filename: str, content: bytes, fallback: str) -> str:
    lower = filename.lower()
    if "gstr1" in lower or "r1" in lower:
        return "GSTR1"
    if "gstr3b" in lower or "3b" in lower:
        return "GSTR3B"
    if "gstr2b" in lower or "2b" in lower:
        return "GSTR2B"
    if "purchase" in lower or "books" in lower or "register" in lower:
        return "PURCHASE_REGISTER"
    if lower.endswith(".json"):
        try:
            obj = json.loads(content.decode("utf-8"))
            if "sup_details" in obj or "itc_elg" in obj:
                return "GSTR3B"
            if "docdata" in obj or ("data" in obj and isinstance(obj["data"], dict) and "docdata" in obj["data"]):
                return "GSTR2B"
            if any(k in obj for k in ("b2b", "b2cs", "b2cl", "cdnr", "exp")):
                return "GSTR1"
        except Exception:
            pass
    return fallback


def _split_multi_period_purchase(
    db: Session,
    *,
    primary_upload: UploadedFile,
    periods: List[str],
    logs: List[str],
) -> List[UploadedFile]:
    """Bucket parsed Purchase Register rows by invoice_date month across selected periods."""
    records = (
        db.query(NormalizedPurchaseRecord)
        .filter(NormalizedPurchaseRecord.uploaded_file_id == primary_upload.id)
        .all()
    )
    if not records:
        return [primary_upload]

    period_set = set(periods)
    buckets: Dict[str, List[NormalizedPurchaseRecord]] = {p: [] for p in periods}
    outside_count = 0
    for rec in records:
        if rec.invoice_date:
            inv_p = f"{rec.invoice_date.month:02d}{rec.invoice_date.year}"
            if inv_p in period_set:
                buckets[inv_p].append(rec)
                continue
        outside_count += 1
        buckets[periods[0]].append(rec)

    non_empty = [p for p in periods if buckets[p]]
    if not non_empty:
        return [primary_upload]

    if outside_count:
        logs.append(
            f"Attributed {outside_count} row(s) without an in-range invoice_date to opening period {periods[0]}."
        )

    summary_parts = [f"{p}: {len(buckets[p])} rows" for p in non_empty]
    logs.append(f"Distributed across {len(non_empty)} period(s): {', '.join(summary_parts)}.")

    first_p = non_empty[0]
    primary_upload.tax_period = first_p
    primary_upload.financial_year = period_to_fy(first_p)
    primary_upload.row_count = len(buckets[first_p])
    for rec in buckets[first_p]:
        rec.tax_period = first_p

    out_files: List[UploadedFile] = [primary_upload]
    for p in non_empty[1:]:
        p_recs = buckets[p]
        dup = _check_duplicate_upload(
            db,
            primary_upload.client_id,
            primary_upload.gstin_id,
            primary_upload.return_type,
            p,
            primary_upload.sha256_hash,
        )
        if dup:
            for rec in p_recs:
                db.delete(rec)
            dup_uf = UploadedFile(
                client_id=primary_upload.client_id,
                gstin_id=primary_upload.gstin_id,
                return_type=primary_upload.return_type,
                financial_year=period_to_fy(p),
                tax_period=p,
                original_filename=primary_upload.original_filename,
                file_format=primary_upload.file_format,
                file_size_bytes=primary_upload.file_size_bytes,
                sha256_hash=primary_upload.sha256_hash,
                stored_path=primary_upload.stored_path,
                status="DUPLICATE",
                is_duplicate_of_id=dup.id,
                parent_zip_file_id=primary_upload.parent_zip_file_id,
                row_count=0,
                validation_errors_json=[f"Duplicate upload detected for period {p} (matches file ID #{dup.id})."],
                processing_logs_json=["Skipped normalization for this period to preserve idempotency."],
                uploaded_by=primary_upload.uploaded_by,
            )
            db.add(dup_uf)
            db.flush()
            out_files.append(dup_uf)
            continue

        uf_p = UploadedFile(
            client_id=primary_upload.client_id,
            gstin_id=primary_upload.gstin_id,
            return_type=primary_upload.return_type,
            financial_year=period_to_fy(p),
            tax_period=p,
            original_filename=primary_upload.original_filename,
            file_format=primary_upload.file_format,
            file_size_bytes=primary_upload.file_size_bytes,
            sha256_hash=primary_upload.sha256_hash,
            stored_path=primary_upload.stored_path,
            status="PARSED",
            parent_zip_file_id=primary_upload.parent_zip_file_id,
            row_count=len(p_recs),
            validation_errors_json=list(primary_upload.validation_errors_json or []),
            processing_logs_json=[
                f"Split from multi-period upload #{primary_upload.id} ({primary_upload.original_filename}) for period {p} ({len(p_recs)} rows)."
            ],
            uploaded_by=primary_upload.uploaded_by,
        )
        db.add(uf_p)
        db.flush()
        for rec in p_recs:
            rec.uploaded_file_id = uf_p.id
            rec.tax_period = p
        out_files.append(uf_p)

    primary_upload.processing_logs_json = list(logs)
    db.flush()
    return out_files


def process_upload(
    db: Session,
    *,
    client_gstin: ClientGstin,
    return_type: str,
    tax_period: str,
    original_filename: str,
    content: bytes,
    uploaded_by: int,
    mapping_profile_id: Optional[int] = None,
    parent_zip_file_id: Optional[int] = None,
    target_periods: Optional[List[str]] = None,
) -> List[UploadedFile]:
    """
    Validate, securely store, check duplicates, and parse an uploaded GST file or ZIP archive.
    Supports single MMYYYY tax_period or multiple target_periods (e.g., Apr-Sep consolidated books or multi-month ZIP).
    Returns list of created UploadedFile records.
    """
    periods = list(dict.fromkeys(p.strip() for p in (target_periods or [tax_period]) if p and p.strip()))
    if not periods:
        periods = [tax_period]
    for p in periods:
        ok_p, err_p = validate_tax_period(p)
        if not ok_p:
            raise ValueError(err_p)
    tax_period = periods[0]
    fy = period_to_fy(tax_period)

    stored_path, sha, file_format = save_client_file(
        client_id=client_gstin.client_id,
        gstin_id=client_gstin.id,
        tax_period=tax_period,
        original_filename=original_filename,
        content=content,
    )

    existing_dup = _check_duplicate_upload(
        db, client_gstin.client_id, client_gstin.id, return_type, tax_period, sha
    )
    if existing_dup and file_format != "ZIP" and len(periods) == 1:
        dup_rec = UploadedFile(
            client_id=client_gstin.client_id,
            gstin_id=client_gstin.id,
            return_type=return_type,
            financial_year=fy,
            tax_period=tax_period,
            original_filename=original_filename,
            file_format=file_format,
            file_size_bytes=len(content),
            sha256_hash=sha,
            stored_path=stored_path,
            status="DUPLICATE",
            is_duplicate_of_id=existing_dup.id,
            parent_zip_file_id=parent_zip_file_id,
            row_count=0,
            validation_errors_json=[f"Duplicate upload detected (matches file ID #{existing_dup.id})."],
            processing_logs_json=["Skipped normalization to preserve idempotency."],
            uploaded_by=uploaded_by,
        )
        db.add(dup_rec)
        db.flush()
        return [dup_rec]

    if file_format == "ZIP":
        zip_errors: List[str] = []
        zip_logs: List[str] = ["Inspecting ZIP archive contents..."]
        zip_rec = UploadedFile(
            client_id=client_gstin.client_id,
            gstin_id=client_gstin.id,
            return_type=return_type,
            financial_year=fy,
            tax_period=tax_period,
            original_filename=original_filename,
            file_format="ZIP",
            file_size_bytes=len(content),
            sha256_hash=sha,
            stored_path=stored_path,
            status="PARSED",
            row_count=0,
            validation_errors_json=[],
            processing_logs_json=[],
            uploaded_by=uploaded_by,
        )
        db.add(zip_rec)
        db.flush()

        created_files: List[UploadedFile] = [zip_rec]
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > 100 * 1024 * 1024:
                    raise ValueError("ZIP archive uncompressed size exceeds 100 MB safety limit.")

                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    member_name = info.filename
                    if ".." in Path(member_name).parts or member_name.startswith(("/", "\\")):
                        zip_errors.append(f"Rejected unsafe archive path: {member_name}")
                        continue
                    ext = Path(member_name).suffix.lower()
                    if ext not in {".json", ".xlsx", ".csv"}:
                        zip_errors.append(f"Unsupported file skipped inside ZIP: {member_name}")
                        continue
                    member_bytes = zf.read(info)
                    inferred_rt = _infer_return_type_from_name_or_json(member_name, member_bytes, return_type)
                    sub_files = process_upload(
                        db,
                        client_gstin=client_gstin,
                        return_type=inferred_rt,
                        tax_period=tax_period,
                        original_filename=Path(member_name).name,
                        content=member_bytes,
                        uploaded_by=uploaded_by,
                        mapping_profile_id=mapping_profile_id,
                        parent_zip_file_id=zip_rec.id,
                        target_periods=periods,
                    )
                    created_files.extend(sub_files)
                    zip_logs.append(f"Extracted and processed '{member_name}' as {inferred_rt}.")
        except zipfile.BadZipFile:
            zip_errors.append("Invalid or corrupted ZIP archive.")
            zip_rec.status = "FAILED"
        except Exception as exc:
            zip_errors.append(str(exc))
            zip_rec.status = "FAILED"

        zip_rec.validation_errors_json = zip_errors
        zip_rec.processing_logs_json = zip_logs
        zip_rec.row_count = sum(f.row_count for f in created_files[1:])
        db.flush()
        return created_files

    # Single JSON / XLSX / CSV upload
    errors: List[str] = []
    logs: List[str] = [f"Stored immutable source file at {stored_path} (SHA-256: {sha[:12]}...)"]
    upload = UploadedFile(
        client_id=client_gstin.client_id,
        gstin_id=client_gstin.id,
        return_type=return_type,
        financial_year=fy,
        tax_period=tax_period,
        original_filename=original_filename,
        file_format=file_format,
        file_size_bytes=len(content),
        sha256_hash=sha,
        stored_path=stored_path,
        status="PARSED",
        parent_zip_file_id=parent_zip_file_id,
        row_count=0,
        validation_errors_json=[],
        processing_logs_json=[],
        uploaded_by=uploaded_by,
    )
    db.add(upload)
    db.flush()

    row_count = 0
    try:
        if file_format == "JSON":
            try:
                payload = json.loads(content.decode("utf-8"))
            except Exception as exc:
                raise ValueError(f"Invalid JSON file: {exc}") from exc
            if not isinstance(payload, dict):
                raise ValueError("Expected top-level JSON object for GST portal return.")

            detected_period = _validate_portal_header(
                payload, client_gstin.gstin, tax_period, errors, logs, allowed_periods=periods
            )
            if not errors and detected_period != upload.tax_period:
                upload.tax_period = detected_period
                upload.financial_year = period_to_fy(detected_period)
            if not errors:
                dup_for_detected = _check_duplicate_upload(
                    db, client_gstin.client_id, client_gstin.id, return_type, upload.tax_period, sha
                )
                if dup_for_detected and dup_for_detected.id != upload.id:
                    upload.status = "DUPLICATE"
                    upload.is_duplicate_of_id = dup_for_detected.id
                    errors.append(f"Duplicate upload detected (matches file ID #{dup_for_detected.id}).")
                    logs.append("Skipped normalization to preserve idempotency.")
            if errors or upload.status == "DUPLICATE":
                if not errors and upload.status != "DUPLICATE":
                    upload.status = "FAILED"
                elif errors and upload.status != "DUPLICATE":
                    upload.status = "FAILED"
            elif return_type == "GSTR1":
                row_count = _parse_gstr1_json(db, upload, payload, logs)
            elif return_type == "GSTR3B":
                row_count = _parse_gstr3b_json(db, upload, payload, logs)
            elif return_type == "GSTR2B":
                row_count = _parse_gstr2b_json(db, upload, payload, logs)
            else:
                raise ValueError("Purchase Register JSON is not supported; please upload Excel (.xlsx) or CSV (.csv).")
        else:
            col_map = DEFAULT_PR_COLUMN_MAP
            if mapping_profile_id:
                prof = db.query(MappingProfile).filter(MappingProfile.id == mapping_profile_id).first()
                if prof and prof.column_map_json:
                    col_map = prof.column_map_json

            if return_type == "PURCHASE_REGISTER":
                row_count = _parse_purchase_tabular(db, upload, content, file_format, col_map, errors, logs)
                if row_count == 0 and errors:
                    upload.status = "FAILED"
            elif return_type == "GSTR3B":
                row_count = _parse_gstr3b_tabular(db, upload, content, file_format, errors, logs)
                if row_count == 0:
                    upload.status = "FAILED"
            elif return_type in ("GSTR1", "GSTR2B"):
                row_count = _parse_gstr1_or_2b_tabular(db, upload, return_type, content, file_format, errors, logs)
                if row_count == 0:
                    upload.status = "FAILED"
            else:
                raise ValueError(f"Unsupported return type '{return_type}'")

    except Exception as exc:
        errors.append(str(exc))
        upload.status = "FAILED"
        logs.append(f"Processing failed: {exc}")

    upload.row_count = row_count
    upload.validation_errors_json = errors
    upload.processing_logs_json = logs
    db.flush()

    if len(periods) > 1 and return_type == "PURCHASE_REGISTER" and upload.status == "PARSED" and row_count > 0:
        return _split_multi_period_purchase(
            db,
            primary_upload=upload,
            periods=periods,
            logs=logs,
        )

    return [upload]
