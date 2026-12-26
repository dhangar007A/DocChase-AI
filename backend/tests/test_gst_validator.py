from decimal import Decimal

import pytest

from app.services.gst_validator import (
    compute_gstin_check_char,
    is_valid_gstin,
    normalize_gstin,
    validate_invoice_fields,
)


def _make_valid_gstin(prefix14: str) -> str:
    return prefix14 + compute_gstin_check_char(prefix14)


def test_normalize_gstin():
    assert normalize_gstin("  27aabcu9603r1zm ") == "27AABCU9603R1ZM"
    assert normalize_gstin("27 AABCU 9603 R1Z M") == "27AABCU9603R1ZM"
    assert normalize_gstin(None) == ""
    assert normalize_gstin("") == ""


def test_valid_gstins():
    # Dynamically compute known valid 14-char GSTIN prefixes
    maharashtra = _make_valid_gstin("27AABCU9603R1Z")
    karnataka = _make_valid_gstin("29AAACB1234F1Z")
    delhi = _make_valid_gstin("07AAACH7409R1Z")
    other_territory = _make_valid_gstin("97AABCU9603R1Z")

    assert is_valid_gstin(maharashtra) is True
    assert is_valid_gstin(f"  {maharashtra.lower()}  ") is True
    assert is_valid_gstin(karnataka) is True
    assert is_valid_gstin(delhi) is True
    assert is_valid_gstin(other_territory) is True


def test_invalid_gstin_bad_checksum():
    valid = _make_valid_gstin("27AABCU9603R1Z")
    wrong_char = "A" if valid[-1] != "A" else "B"
    tampered = valid[:-1] + wrong_char
    assert is_valid_gstin(tampered) is False


@pytest.mark.parametrize(
    "bad_gstin",
    [
        "",
        None,
        "27AABCU9603R1",  # too short
        "27AABCU9603R1ZM0",  # too long
        "00AABCU9603R1ZM",  # invalid state code 00
        "39AABCU9603R1ZM",  # invalid state code 39
        "99AABCU9603R1ZM",  # invalid state code 99
        "27123459603R1ZM",  # digits where PAN letters expected
        "27AABCU9603R1AM",  # missing Z at index 13
    ],
)
def test_invalid_gstin_formats_and_state_codes(bad_gstin):
    assert is_valid_gstin(bad_gstin) is False


def test_validate_clean_intrastate_invoice():
    gstin = _make_valid_gstin("27AABCU9603R1Z")
    flags = validate_invoice_fields(
        supplier_gstin=gstin,
        invoice_no="INV/2026-27/0412",
        taxable_value=Decimal("10000.00"),
        cgst=Decimal("900.00"),
        sgst=Decimal("900.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("11800.00"),
        confidence_score=0.96,
    )
    assert flags == []


def test_validate_clean_interstate_invoice():
    gstin = _make_valid_gstin("29AAACB1234F1Z")
    flags = validate_invoice_fields(
        supplier_gstin=gstin,
        invoice_no="INV-9001",
        taxable_value=Decimal("5000.00"),
        cgst=Decimal("0.00"),
        sgst=Decimal("0.00"),
        igst=Decimal("900.00"),
        grand_total=Decimal("5900.00"),
        confidence_score=0.91,
    )
    assert flags == []


def test_validate_exempt_invoice():
    gstin = _make_valid_gstin("27AABCU9603R1Z")
    flags = validate_invoice_fields(
        supplier_gstin=gstin,
        invoice_no="EX-001",
        taxable_value=Decimal("2500.00"),
        cgst=0,
        sgst=0,
        igst=0,
        grand_total=Decimal("2500.00"),
    )
    assert flags == []


def test_validate_rounding_tolerance_boundary():
    gstin = _make_valid_gstin("27AABCU9603R1Z")
    # Diff exactly 1.00 is tolerated
    flags_ok = validate_invoice_fields(
        supplier_gstin=gstin,
        invoice_no="RND-1",
        taxable_value=Decimal("100.00"),
        cgst=Decimal("9.00"),
        sgst=Decimal("9.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("119.00"),
    )
    assert flags_ok == []

    # Diff 1.01 must be flagged
    flags_bad = validate_invoice_fields(
        supplier_gstin=gstin,
        invoice_no="RND-2",
        taxable_value=Decimal("100.00"),
        cgst=Decimal("9.00"),
        sgst=Decimal("9.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("119.01"),
    )
    assert "TOTAL_MISMATCH_INR_1.01" in flags_bad


def test_validate_all_flag_triggers():
    flags = validate_invoice_fields(
        supplier_gstin="27AABCU9603R1Z0",  # invalid checksum
        invoice_no="   ",
        taxable_value=Decimal("1000.00"),
        cgst=Decimal("90.00"),
        sgst=Decimal("80.00"),  # unequal > 0.50
        igst=Decimal("180.00"),  # conflicts with cgst/sgst
        grand_total=Decimal("0.00"),  # non-positive & total mismatch
        confidence_score=0.72,
    )
    assert "MISSING_INVOICE_NO" in flags
    assert "INVALID_GSTIN_CHECKSUM" in flags
    assert "CONFLICT_IGST_AND_CGST_SGST" in flags
    assert "UNEQUAL_CGST_SGST" in flags
    assert "NON_POSITIVE_TOTAL" in flags
    assert "LOW_CONFIDENCE" in flags
    assert "TOTAL_MISMATCH_INR_1350.00" in flags


def test_validate_missing_gstin():
    flags = validate_invoice_fields(
        supplier_gstin=None,
        invoice_no="INV-1",
        taxable_value=100,
        cgst=9,
        sgst=9,
        igst=0,
        grand_total=118,
    )
    assert flags == ["MISSING_GSTIN"]
