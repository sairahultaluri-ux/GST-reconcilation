import re
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP
from typing import Any

ZERO = Decimal("0.00")
HUNDRED = Decimal("100")

ROUNDING_MAP = {
    "ROUND_HALF_UP": ROUND_HALF_UP,
    "ROUND_HALF_EVEN": ROUND_HALF_EVEN,
    "ROUND_UP": ROUND_UP,
    "ROUND_DOWN": ROUND_DOWN,
}


def to_decimal(value: Any, default: Decimal = ZERO) -> Decimal:
    """Safely convert numeric or string values to Decimal without float precision drift."""
    if value is None or value == "":
        return default
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        # Convert float through string representation to avoid binary float artifacts
        if value != value:  # NaN check
            return default
        return Decimal(str(value))
    try:
        cleaned = str(value).strip().replace(",", "")
        # Handle Tally Debit/Credit suffixes like '35090.65 Dr' or '459683.00 Cr'
        cleaned = re.sub(r"\s+(dr|cr)$", "", cleaned, flags=re.IGNORECASE).strip()
        if cleaned in ("", "-", "NA", "N/A", "null", "None", "nan", "NaN"):
            return default
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return default


def quantize_amount(
    value: Any,
    places: int = 2,
    rounding_mode: str = "ROUND_HALF_UP",
) -> Decimal:
    """Quantize a Decimal amount using the configured rounding strategy."""
    dec = to_decimal(value)
    exp = Decimal("1") if places <= 0 else Decimal(f"1.{'0' * places}")
    strategy = ROUNDING_MAP.get(rounding_mode, ROUND_HALF_UP)
    return dec.quantize(exp, rounding=strategy)


def pct_difference(primary: Decimal, comparison: Decimal) -> Decimal:
    """Calculate percentage difference relative to primary; returns 0.00 if both zero or 100.00 if primary is zero."""
    p = to_decimal(primary)
    c = to_decimal(comparison)
    diff = p - c
    if p == ZERO and c == ZERO:
        return ZERO
    if p == ZERO:
        return HUNDRED if diff != ZERO else ZERO
    return quantize_amount((diff / abs(p)) * HUNDRED, places=2)


def within_tolerance(
    a: Decimal,
    b: Decimal,
    abs_tolerance: Decimal = Decimal("1.00"),
    pct_tolerance: Decimal = Decimal("0.00"),
) -> bool:
    """Check whether |a - b| satisfies either absolute or percentage tolerance."""
    da = to_decimal(a)
    db = to_decimal(b)
    diff = abs(da - db)
    if diff <= to_decimal(abs_tolerance):
        return True
    if to_decimal(pct_tolerance) > ZERO:
        base = max(abs(da), abs(db))
        if base > ZERO and ((diff / base) * HUNDRED) <= to_decimal(pct_tolerance):
            return True
    return False
