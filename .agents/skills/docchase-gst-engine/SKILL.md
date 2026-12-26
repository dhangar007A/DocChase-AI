---
name: docchase-gst-engine
description: >-
  Domain rules and implementation guide for DocChase AI's deterministic Indian GST
  validation engine (Mod-36 GSTIN checksum, state codes, tax split validation,
  and standardized validation_flags). Use when editing or testing gst_validator.py,
  review verification, or invoice export highlighting.
---

# DocChase AI — GST Validation Engine Skill

The validation engine (`backend/app/services/gst_validator.py`) MUST remain a **pure, side-effect-free module** with 100% unit test coverage.

## 1. Official 15-Character GSTIN Checksum (Mod-36)

1. Strip surrounding whitespace and uppercase the input.
2. Match regex: `^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`
3. Verify `gstin[:2]` is in valid Indian state/UT codes: `"01"`–`"38"` and `"97"`.
4. Checksum over indices `0..13` using `ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"`:
   - `code_point = ALPHABET.index(char)`
   - `factor = 1` if `idx % 2 == 0` else `2`
   - `product = code_point * factor`
   - `digit = (product // 36) + (product % 36)`
   - `total = sum(digit)`
   - `expected_char = ALPHABET[(36 - (total % 36)) % 36]`
5. Valid iff `gstin[14] == expected_char`.

## 2. Standardized `validation_flags`

| Flag Code | Trigger Condition |
| :--- | :--- |
| `MISSING_INVOICE_NO` | `invoice_no` is empty or whitespace-only. |
| `MISSING_GSTIN` | `supplier_gstin` is empty or whitespace-only. |
| `INVALID_GSTIN_CHECKSUM` | Non-empty GSTIN fails regex, state code check, or Mod-36 checksum. |
| `CONFLICT_IGST_AND_CGST_SGST` | `igst > 0` AND (`cgst > 0` OR `sgst > 0`). |
| `UNEQUAL_CGST_SGST` | Either `cgst > 0` or `sgst > 0`, and `abs(cgst - sgst) > 0.50`. |
| `TOTAL_MISMATCH_INR_<diff>` | `abs((taxable_value + cgst + sgst + igst) - grand_total) > 1.00`. Format `<diff>` to 2 decimals (e.g., `TOTAL_MISMATCH_INR_10.50`). |
| `NON_POSITIVE_TOTAL` | `grand_total <= 0`. |
| `LOW_CONFIDENCE` | `confidence_score < 0.85` (when provided). |
| `DUPLICATE_INVOICE` | `(client_id, supplier_gstin, invoice_no)` already exists in DB (added by caller, not pure validator). |

## 3. Edge Cases to Always Test

- Lowercase / whitespace-padded valid GSTINs (must normalize cleanly).
- Valid GSTIN with altered 15th check digit (must fail).
- Invalid state code like `00` or `99` (must fail).
- Zero-rated / exempt invoice with `taxable_value == grand_total` and all taxes `0` (must pass if positive total and valid GSTIN/invoice no).
- Rounding tolerance of `<= ₹1.00` on `grand_total` (must NOT flag mismatch).
- `₹1.01` discrepancy on `grand_total` (MUST flag `TOTAL_MISMATCH_INR_1.01`).
- Use `Decimal` arithmetic (`quantize(Decimal("0.01"))`) to avoid binary float artifacts.
