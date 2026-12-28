"""Tally Prime Purchase Voucher XML exporter.

Produces a standard <ENVELOPE> XML import payload containing one
<VOUCHER VCHTYPE="Purchase" ACTION="Create"> per verified invoice with
balanced ALLLEDGERENTRIES.LIST entries for Purchase, Input CGST/SGST/IGST,
and Supplier Party Ledger.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from xml.etree.ElementTree import Element, SubElement, tostring

from app.models import ExtractedInvoice


def _format_tally_date(iso_date: str | None) -> str:
    if not iso_date:
        return ""
    cleaned = iso_date.strip().replace("-", "").replace("/", "")
    return cleaned if len(cleaned) == 8 and cleaned.isdigit() else ""


def _add_ledger_entry(
    voucher: Element,
    ledger_name: str,
    amount: Decimal,
    is_deemed_positive: bool,
) -> None:
    entry = SubElement(voucher, "ALLLEDGERENTRIES.LIST")
    SubElement(entry, "LEDGERNAME").text = ledger_name
    SubElement(entry, "ISDEEMEDPOSITIVE").text = "Yes" if is_deemed_positive else "No"
    # Tally convention: debit entries (ISDEEMEDPOSITIVE=Yes) carry negative AMOUNT
    signed = -abs(amount) if is_deemed_positive else abs(amount)
    SubElement(entry, "AMOUNT").text = f"{signed:.2f}"


def build_tally_purchase_xml(
    company_name: str,
    invoices: Sequence[ExtractedInvoice],
) -> bytes:
    """Build Tally Prime compatible XML for a list of invoices."""
    envelope = Element("ENVELOPE")

    header = SubElement(envelope, "HEADER")
    SubElement(header, "TALLYREQUEST").text = "Import Data"

    body = SubElement(envelope, "BODY")
    import_data = SubElement(body, "IMPORTDATA")

    req_desc = SubElement(import_data, "REQUESTDESC")
    SubElement(req_desc, "REPORTNAME").text = "Vouchers"
    static_vars = SubElement(req_desc, "STATICVARIABLES")
    SubElement(static_vars, "SVCURRENTCOMPANY").text = company_name

    req_data = SubElement(import_data, "REQUESTDATA")

    for inv in invoices:
        tally_msg = SubElement(req_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
        voucher = SubElement(
            tally_msg,
            "VOUCHER",
            {"VCHTYPE": "Purchase", "ACTION": "Create"},
        )
        tally_date = _format_tally_date(inv.invoice_date)
        SubElement(voucher, "DATE").text = tally_date
        SubElement(voucher, "EFFECTIVEDATE").text = tally_date
        SubElement(voucher, "VOUCHERTYPENAME").text = "Purchase"
        SubElement(voucher, "REFERENCE").text = inv.invoice_no or ""
        party_name = inv.supplier_name or "Sundry Creditor"
        SubElement(voucher, "PARTYLEDGERNAME").text = party_name
        SubElement(voucher, "PARTYGSTIN").text = inv.supplier_gstin or ""

        taxable = Decimal(str(inv.taxable_value or 0)).quantize(Decimal("0.01"))
        cgst = Decimal(str(inv.cgst or 0)).quantize(Decimal("0.01"))
        sgst = Decimal(str(inv.sgst or 0)).quantize(Decimal("0.01"))
        igst = Decimal(str(inv.igst or 0)).quantize(Decimal("0.01"))
        grand_total = Decimal(str(inv.grand_total or 0)).quantize(Decimal("0.01"))

        # Credit Party Ledger (total payable)
        _add_ledger_entry(voucher, party_name, grand_total, is_deemed_positive=False)

        # Debit Purchase Account
        if taxable > 0:
            _add_ledger_entry(voucher, "Purchase Account", taxable, is_deemed_positive=True)
        # Debit Input GST ledgers
        if cgst > 0:
            _add_ledger_entry(voucher, "Input CGST", cgst, is_deemed_positive=True)
        if sgst > 0:
            _add_ledger_entry(voucher, "Input SGST", sgst, is_deemed_positive=True)
        if igst > 0:
            _add_ledger_entry(voucher, "Input IGST", igst, is_deemed_positive=True)

        # Balance any rounding / total difference via Round Off ledger
        line_sum = taxable + cgst + sgst + igst
        round_off = (grand_total - line_sum).quantize(Decimal("0.01"))
        if round_off != Decimal("0.00"):
            _add_ledger_entry(
                voucher,
                "Round Off",
                abs(round_off),
                is_deemed_positive=(round_off > 0),
            )

    return b'<?xml version="1.0" encoding="utf-8"?>\n' + tostring(envelope, encoding="utf-8")
