import re
from datetime import date
from typing import Optional, Tuple

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
MOD36_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

STATE_CODES = {
    "01": "Jammu & Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "25": "Daman & Diu",
    "26": "Dadra & Nagar Haveli and Daman & Diu",
    "27": "Maharashtra",
    "28": "Andhra Pradesh (Old)",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman & Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
}


def compute_gstin_checksum(gstin_prefix14: str) -> str:
    """Compute the 15th check digit of a 15-character GSTIN using Mod-36 algorithm."""
    factor = 2
    total = 0
    for ch in reversed(gstin_prefix14):
        code_point = MOD36_CHARS.index(ch)
        digit = factor * code_point
        factor = 1 if factor == 2 else 2
        digit = (digit // 36) + (digit % 36)
        total += digit
    remainder = total % 36
    check_code_point = (36 - remainder) % 36
    return MOD36_CHARS[check_code_point]


def validate_gstin(gstin: str, verify_checksum: bool = True) -> Tuple[bool, str, Optional[str], Optional[str]]:
    """
    Validate GSTIN format, state code, and optional Mod-36 checksum.
    Returns (is_valid, error_message_or_empty, state_code, state_name).
    """
    if not gstin:
        return False, "GSTIN is required", None, None

    cleaned = gstin.strip().upper()
    if len(cleaned) != 15:
        return False, f"GSTIN '{cleaned}' must be 15 characters long", None, None

    if not GSTIN_REGEX.match(cleaned):
        return False, f"GSTIN '{cleaned}' does not match Indian GSTIN structure", None, None

    state_code = cleaned[:2]
    state_name = STATE_CODES.get(state_code)
    if not state_name:
        return False, f"Invalid GSTIN state code '{state_code}'", None, None

    if verify_checksum:
        expected = compute_gstin_checksum(cleaned[:14])
        if cleaned[14] != expected:
            return (
                False,
                f"Invalid GSTIN check digit for '{cleaned}' (expected '{expected}', got '{cleaned[14]}')",
                state_code,
                state_name,
            )

    return True, "", state_code, state_name


def extract_pan_from_gstin(gstin: str) -> Optional[str]:
    cleaned = (gstin or "").strip().upper()
    if len(cleaned) == 15:
        return cleaned[2:12]
    return None


def validate_tax_period(tax_period: str) -> Tuple[bool, str]:
    """Validate MMYYYY tax period format (e.g., 042025 for April 2025)."""
    if not tax_period or not re.match(r"^(0[1-9]|1[0-2])[0-9]{4}$", tax_period.strip()):
        return False, f"Tax period '{tax_period}' must be in MMYYYY format (e.g., 042025)"
    return True, ""


def period_to_fy(tax_period: str) -> str:
    """Convert MMYYYY (e.g., 042025 or 012026) to Indian Financial Year string (e.g., 2025-26)."""
    ok, err = validate_tax_period(tax_period)
    if not ok:
        raise ValueError(err)
    month = int(tax_period[:2])
    year = int(tax_period[2:])
    start_year = year if month >= 4 else year - 1
    end_short = str((start_year + 1) % 100).zfill(2)
    return f"{start_year}-{end_short}"


def period_end_date(tax_period: str) -> date:
    """Return the last calendar day of MMYYYY period."""
    import calendar

    month = int(tax_period[:2])
    year = int(tax_period[2:])
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, last_day)


def fy_periods(financial_year: str) -> list[str]:
    """Return ordered list of 12 MMYYYY periods for FY 'YYYY-YY' (Apr to Mar)."""
    m = re.match(r"^(\d{4})-(\d{2})$", financial_year.strip())
    if not m:
        raise ValueError(f"Invalid financial year '{financial_year}', expected YYYY-YY")
    start_year = int(m.group(1))
    end_year = start_year + 1
    months = [f"{str(mo).zfill(2)}{start_year}" for mo in range(4, 13)]
    months += [f"{str(mo).zfill(2)}{end_year}" for mo in range(1, 4)]
    return months
