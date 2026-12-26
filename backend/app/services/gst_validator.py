"""Deterministic Indian GST validation engine.

Pure, side-effect-free module implementing:
- Official 15-character GSTIN format & Mod-36 checksum validation
- Valid Indian state/UT code verification
- Intra-state vs inter-state tax conflict checks
- Exact Decimal arithmetic verification against grand total
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
VALID_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97"}

TOTAL_TOLERANCE = Decimal("1.00")
CGST_SGST_TOLERANCE = Decimal("0.50")
MIN_CONFIDENCE = 0.85


def normalize_gstin(raw: str | None) -> str:
    if not raw:
        return ""
    return "".join(raw.split()).upper()


def compute_gstin_check_char(first_14: str) -> str:
    """Compute the 15th Mod-36 check character for the first 14 chars of a GSTIN."""
    if len(first_14) != 14:
        raise ValueError("Expected exactly 14 characters to compute GSTIN check digit")
    total = 0
    for idx, ch in enumerate(first_14):
        code_point = ALPHABET.index(ch)
        factor = 1 if idx % 2 == 0 else 2
        product = code_point * factor
        digit = (product // 36) + (product % 36)
        total += digit
    return ALPHABET[(36 - (total % 36)) % 36]


def is_valid_gstin(raw_gstin: str | None) -> bool:
    """Validate format, state code, and Mod-36 check digit of an Indian GSTIN."""
    gstin = normalize_gstin(raw_gstin)
    if not GSTIN_REGEX.match(gstin):
        return False
    if gstin[:2] not in VALID_STATE_CODES:
        return False
    try:
        expected = compute_gstin_check_char(gstin[:14])
    except ValueError:
        return False
    return gstin[14] == expected


def _to_decimal(value: Decimal | float | int | str | None) -> Decimal:
    if value is None or value == "":
        return Decimal("0.00")
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def validate_invoice_fields(
    *,
    supplier_gstin: str | None,
    invoice_no: str | None,
    taxable_value: Decimal | float | int | str | None,
    cgst: Decimal | float | int | str | None,
    sgst: Decimal | float | int | str | None,
    igst: Decimal | float | int | str | None,
    grand_total: Decimal | float | int | str | None,
    confidence_score: float | None = None,
) -> list[str]:
    """Validate extracted or edited GST invoice fields and return standardized flags."""
    flags: list[str] = []

    if not invoice_no or not str(invoice_no).strip():
        flags.append("MISSING_INVOICE_NO")

    gstin = normalize_gstin(supplier_gstin)
    if not gstin:
        flags.append("MISSING_GSTIN")
    elif not is_valid_gstin(gstin):
        flags.append("INVALID_GSTIN_CHECKSUM")

    taxable_d = _to_decimal(taxable_value)
    cgst_d = _to_decimal(cgst)
    sgst_d = _to_decimal(sgst)
    igst_d = _to_decimal(igst)
    total_d = _to_decimal(grand_total)

    if igst_d > 0 and (cgst_d > 0 or sgst_d > 0):
        flags.append("CONFLICT_IGST_AND_CGST_SGST")

    if (cgst_d > 0 or sgst_d > 0) and abs(cgst_d - sgst_d) > CGST_SGST_TOLERANCE:
        flags.append("UNEQUAL_CGST_SGST")

    if total_d <= 0:
        flags.append("NON_POSITIVE_TOTAL")

    computed_total = taxable_d + cgst_d + sgst_d + igst_d
    diff = abs(computed_total - total_d)
    if diff > TOTAL_TOLERANCE:
        flags.append(f"TOTAL_MISMATCH_INR_{diff:.2f}")

    if confidence_score is not None and confidence_score < MIN_CONFIDENCE:
        flags.append("LOW_CONFIDENCE")

    return flags
