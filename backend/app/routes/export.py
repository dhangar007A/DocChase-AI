import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Client, ExtractedInvoice, User
from app.security import get_current_user
from app.services import storage
from app.services.excel_exporter import build_excel_workbook
from app.services.tally_xml_exporter import build_tally_purchase_xml

router = APIRouter(prefix="/api/clients", tags=["export"])


def _safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "Client"


@router.get("/{client_id}/export")
def export_client_invoices(
    client_id: str,
    month: str = Query(..., description="Filing month in YYYY-MM format"),
    export_format: Literal["xlsx", "tally_xml"] = Query(default="xlsx", alias="format"),
    verified_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not storage.is_valid_filing_month(month):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="month must be in YYYY-MM format")

    client = (
        db.query(Client)
        .filter(Client.id == client_id, Client.firm_id == current_user.firm_id)
        .first()
    )
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")

    q = db.query(ExtractedInvoice).filter(
        ExtractedInvoice.firm_id == current_user.firm_id,
        ExtractedInvoice.client_id == client.id,
        ExtractedInvoice.filing_month == month,
    )
    if verified_only:
        q = q.filter(ExtractedInvoice.is_verified.is_(True))
    invoices = q.order_by(ExtractedInvoice.invoice_date.asc(), ExtractedInvoice.invoice_no.asc()).all()

    safe_name = _safe_filename(client.business_name)

    if export_format == "tally_xml":
        xml_bytes = build_tally_purchase_xml(client.business_name, invoices)
        return Response(
            content=xml_bytes,
            media_type="application/xml",
            headers={
                "Content-Disposition": f'attachment; filename="DocChase_{safe_name}_{month}.xml"'
            },
        )

    xlsx_bytes = build_excel_workbook(client, month, invoices)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="DocChase_{safe_name}_{month}.xlsx"'
        },
    )
