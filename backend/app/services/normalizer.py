import re
from datetime import date, datetime, timedelta
from typing import Any, Optional


def normalize_gstin(value: Any) -> Optional[str]:
    if value is None:
        return None
    s = str(value).strip().upper()
    return s if s and s not in ("NAN", "NONE", "NULL", "-") else None


def normalize_invoice_number(
    invoice_no: Any,
    strip_special_chars: bool = True,
    strip_leading_zeros: bool = True,
) -> str:
    """
    Normalize invoice number for resilient GSTN vs Books matching while retaining original text.
    Example: 'INV/2025-26/0042' -> 'INV2025260042' or segment-zero-stripped 'INV20252642' if pure numeric.
    """
    if invoice_no is None:
        return ""
    raw = str(invoice_no).strip().upper()
    if not raw or raw in ("NAN", "NONE", "NULL"):
        return ""

    if strip_special_chars:
        # Remove spaces, slashes, hyphens, dots, underscores
        cleaned = re.sub(r"[^A-Z0-9]", "", raw)
    else:
        cleaned = re.sub(r"\s+", "", raw)

    if strip_leading_zeros and cleaned:
        # Strip leading zeros only when invoice is purely numeric or trailing digits after prefix
        if cleaned.isdigit():
            cleaned = cleaned.lstrip("0") or "0"
        else:
            # Normalize leading zeros in trailing numeric sequence e.g. INV00012 -> INV12
            m = re.match(r"^([A-Z]+)(0+)([1-9][0-9]*)$", cleaned)
            if m:
                cleaned = f"{m.group(1)}{m.group(3)}"
    return cleaned


def parse_date(value: Any) -> Optional[date]:
    """Parse common Indian GST & Excel date formats into Python date."""
    if value is None or value == "":
        return None
    if isinstance(value, float) and value != value:
        return None
    if str(value).strip().lower() in ("nat", "nan", "none", "null"):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        # Excel serial date fallback (1899-12-30 epoch)
        try:
            if 20000 <= float(value) <= 80000:
                return (datetime(1899, 12, 30) + timedelta(days=int(value))).date()
        except Exception:
            return None

    text = str(value).strip()
    if not text or text.lower() in ("nan", "nat", "none", "null", "-"):
        return None

    formats = [
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%d.%m.%Y",
        "%d-%m-%y",
        "%d/%m/%y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue

    # ISO timestamp fallback
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def normalize_doc_type(value: Any) -> str:
    if value is None:
        return "INV"
    raw = str(value).strip().upper()
    if raw in ("C", "CN", "CR", "CREDIT", "CREDIT NOTE", "CDNR", "CDN"):
        return "CR"
    if raw in ("D", "DN", "DR", "DEBIT", "DEBIT NOTE"):
        return "DR"
    if raw in ("IMPG", "IMPORT", "BOE", "BILL OF ENTRY"):
        return "IMPG"
    return "INV"


def normalize_supply_category(value: Any) -> str:
    if value is None:
        return "INPUT"
    raw = str(value).strip().upper().replace(" ", "_")
    if "CAPITAL" in raw or raw in ("CG", "CAP_GOODS"):
        return "CAPITAL_GOODS"
    if "SERVICE" in raw or raw == "IS":
        return "INPUT_SERVICE"
    if "INELIGIBLE" in raw or "BLOCKED" in raw or "17(5)" in raw:
        return "INELIGIBLE"
    if "EXEMPT" in raw:
        return "EXEMPT_USE"
    return "INPUT"
