"""Styled openpyxl Excel (.xlsx) exporter for GSTR/Tally-ready invoice workbooks.

Produces 2 sheets:
1. GSTR_Invoices — line-per-invoice ledger with live =SUM(...) totals row and
   amber highlighting on unverified flagged rows.
2. Summary — client metadata, invoice counts, and cross-sheet formula links.
"""

from __future__ import annotations

import io
from collections.abc import Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.models import Client, ExtractedInvoice

HEADER_FILL = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
AMBER_FILL = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
TOTAL_FILL = PatternFill(start_color="E0E7FF", end_color="E0E7FF", fill_type="solid")
TOTAL_FONT = Font(bold=True, size=11)
TITLE_FONT = Font(bold=True, size=14, color="1E3A8A")
LABEL_FONT = Font(bold=True, size=11)
INR_FORMAT = '₹#,##0.00'

HEADERS = [
    "Invoice Date",
    "Invoice No",
    "Supplier Name",
    "Supplier GSTIN",
    "HSN/SAC",
    "Taxable Value",
    "CGST",
    "SGST",
    "IGST",
    "Grand Total",
    "Status",
    "Validation Flags",
]

COLUMN_WIDTHS = {
    1: 14,
    2: 20,
    3: 30,
    4: 18,
    5: 12,
    6: 16,
    7: 14,
    8: 14,
    9: 14,
    10: 16,
    11: 12,
    12: 34,
}


def build_excel_workbook(
    client: Client,
    filing_month: str,
    invoices: Sequence[ExtractedInvoice],
) -> bytes:
    """Build a 2-sheet GSTR-ready .xlsx workbook and return raw bytes."""
    wb = Workbook()

    # ---------- Sheet 1: GSTR_Invoices ----------
    ws = wb.active
    ws.title = "GSTR_Invoices"
    ws.freeze_panes = "A2"

    for col_idx, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(col_idx)].width = COLUMN_WIDTHS[col_idx]
    ws.row_dimensions[1].height = 24

    total_count = len(invoices)
    verified_count = 0
    flagged_count = 0

    for row_idx, inv in enumerate(invoices, start=2):
        flags = list(inv.validation_flags or [])
        is_flagged_unverified = (not inv.is_verified) and bool(flags)
        if inv.is_verified:
            verified_count += 1
            status_label = "VERIFIED"
        elif flags:
            flagged_count += 1
            status_label = "FLAGGED"
        else:
            status_label = "EXTRACTED"

        values = [
            inv.invoice_date or "",
            inv.invoice_no or "",
            inv.supplier_name or "",
            inv.supplier_gstin or "",
            inv.hsn_sac or "",
            float(inv.taxable_value or 0),
            float(inv.cgst or 0),
            float(inv.sgst or 0),
            float(inv.igst or 0),
            float(inv.grand_total or 0),
            status_label,
            ", ".join(flags),
        ]

        for col_idx, val in enumerate(values, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            if is_flagged_unverified:
                cell.fill = AMBER_FILL
            if col_idx in (6, 7, 8, 9, 10):
                cell.number_format = INR_FORMAT
                cell.alignment = Alignment(horizontal="right")

    data_end_row = max(2, 1 + total_count)
    totals_row = 2 + total_count

    ws.cell(row=totals_row, column=1, value="TOTAL").font = TOTAL_FONT
    for col_idx in range(1, len(HEADERS) + 1):
        ws.cell(row=totals_row, column=col_idx).fill = TOTAL_FILL

    for col_idx in (6, 7, 8, 9, 10):
        col_letter = get_column_letter(col_idx)
        cell = ws.cell(row=totals_row, column=col_idx)
        if total_count > 0:
            cell.value = f"=SUM({col_letter}2:{col_letter}{data_end_row})"
        else:
            # Avoid circular reference =SUM(F2:F2) inside row 2 when no invoices exist
            cell.value = 0.0
        cell.font = TOTAL_FONT
        cell.number_format = INR_FORMAT
        cell.alignment = Alignment(horizontal="right")

    # ---------- Sheet 2: Summary ----------
    summary = wb.create_sheet(title="Summary")
    summary.column_dimensions["A"].width = 24
    summary.column_dimensions["B"].width = 32

    summary.cell(row=1, column=1, value="DocChase AI — GSTR Filing Summary").font = TITLE_FONT

    meta_rows = [
        ("Client Name", client.business_name),
        ("Client GSTIN", client.gstin or "N/A"),
        ("Filing Month", filing_month),
        ("Filing Cycle", client.filing_cycle.capitalize()),
        ("", ""),
        ("Total Invoices", total_count),
        ("Verified Invoices", verified_count),
        ("Flagged (Unverified)", flagged_count),
        ("", ""),
        ("Total Taxable Value", f"=GSTR_Invoices!F{totals_row}"),
        ("Total CGST", f"=GSTR_Invoices!G{totals_row}"),
        ("Total SGST", f"=GSTR_Invoices!H{totals_row}"),
        ("Total IGST", f"=GSTR_Invoices!I{totals_row}"),
        ("Grand Total", f"=GSTR_Invoices!J{totals_row}"),
    ]

    for idx, (label, value) in enumerate(meta_rows, start=3):
        lbl_cell = summary.cell(row=idx, column=1, value=label)
        val_cell = summary.cell(row=idx, column=2, value=value)
        if label:
            lbl_cell.font = LABEL_FONT
        if isinstance(value, str) and value.startswith("="):
            val_cell.number_format = INR_FORMAT
            val_cell.font = TOTAL_FONT
            val_cell.alignment = Alignment(horizontal="right")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
