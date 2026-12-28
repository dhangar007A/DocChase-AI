from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ChaseLog, Client, Document, ExtractedInvoice, User
from app.schemas import (
    ClientFilingRowOut,
    DashboardSummaryOut,
    ReviewInvoiceOut,
    ReviewQueueResponse,
    VerifyInvoiceRequest,
)
from app.security import get_current_user
from app.services import storage
from app.services.gst_validator import normalize_gstin, validate_invoice_fields

router = APIRouter(prefix="/api", tags=["review"])


def _to_review_out(inv: ExtractedInvoice, doc: Document, client: Client) -> ReviewInvoiceOut:
    return ReviewInvoiceOut(
        id=inv.id,
        document_id=doc.id,
        client_id=client.id,
        client_name=client.business_name,
        filing_month=inv.filing_month,
        original_filename=doc.original_filename,
        mime_type=doc.mime_type,
        source=doc.source,
        document_status=doc.status,
        confidence_score=doc.confidence_score,
        presigned_url=storage.generate_presigned_url(doc.storage_key),
        supplier_name=inv.supplier_name,
        supplier_gstin=inv.supplier_gstin,
        invoice_no=inv.invoice_no,
        invoice_date=inv.invoice_date,
        hsn_sac=inv.hsn_sac,
        taxable_value=inv.taxable_value,
        cgst=inv.cgst,
        sgst=inv.sgst,
        igst=inv.igst,
        grand_total=inv.grand_total,
        validation_flags=list(inv.validation_flags or []),
        is_verified=inv.is_verified,
        verified_by=inv.verified_by,
        verified_at=inv.verified_at,
        uploaded_at=doc.uploaded_at,
    )


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    month: str = Query(..., description="Filing month in YYYY-MM format"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not storage.is_valid_filing_month(month):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="month must be in YYYY-MM format")

    clients = (
        db.query(Client)
        .filter(Client.firm_id == current_user.firm_id)
        .order_by(Client.business_name.asc())
        .all()
    )

    doc_counts = (
        db.query(Document.client_id, Document.status, func.count(Document.id))
        .filter(Document.firm_id == current_user.firm_id, Document.filing_month == month)
        .group_by(Document.client_id, Document.status)
        .all()
    )
    counts_by_client: dict[str, dict[str, int]] = {}
    for client_id, doc_status, cnt in doc_counts:
        counts_by_client.setdefault(client_id, {})[doc_status] = cnt

    client_ids = [c.id for c in clients]
    last_chase_map: dict[str, datetime] = {}
    if client_ids:
        chase_rows = (
            db.query(ChaseLog.client_id, func.max(ChaseLog.sent_at))
            .filter(ChaseLog.client_id.in_(client_ids), ChaseLog.filing_month == month)
            .group_by(ChaseLog.client_id)
            .all()
        )
        last_chase_map = {cid: ts for cid, ts in chase_rows if ts is not None}

    matrix: list[ClientFilingRowOut] = []
    clients_with_uploads = 0
    total_pending_review = 0
    total_verified = 0

    for c in clients:
        st = counts_by_client.get(c.id, {})
        uploaded = sum(st.values())
        flagged = st.get("FLAGGED", 0)
        extracted = st.get("EXTRACTED", 0)
        verified = st.get("VERIFIED", 0)
        pending = flagged + extracted

        if uploaded > 0:
            clients_with_uploads += 1
        total_pending_review += pending
        total_verified += verified

        matrix.append(
            ClientFilingRowOut(
                client_id=c.id,
                business_name=c.business_name,
                gstin=c.gstin,
                contact_phone=c.contact_phone,
                magic_token=c.magic_token,
                chase_enabled=c.chase_enabled,
                uploaded_count=uploaded,
                flagged_count=flagged,
                verified_count=verified,
                pending_count=pending,
                last_chase_sent_at=last_chase_map.get(c.id),
            )
        )

    total_clients = len(clients)
    uploaded_pct = round((clients_with_uploads / total_clients) * 100, 1) if total_clients > 0 else 0.0

    return DashboardSummaryOut(
        filing_month=month,
        total_clients=total_clients,
        clients_with_uploads=clients_with_uploads,
        clients_uploaded_pct=uploaded_pct,
        pending_review_count=total_pending_review,
        verified_count=total_verified,
        clients=matrix,
    )


@router.get("/review-queue", response_model=ReviewQueueResponse)
def get_review_queue(
    month: str | None = Query(default=None),
    client_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(ExtractedInvoice, Document, Client)
        .join(Document, ExtractedInvoice.document_id == Document.id)
        .join(Client, ExtractedInvoice.client_id == Client.id)
        .filter(ExtractedInvoice.firm_id == current_user.firm_id)
    )
    if month:
        if not storage.is_valid_filing_month(month):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="month must be in YYYY-MM format")
        q = q.filter(ExtractedInvoice.filing_month == month)
    if client_id:
        q = q.filter(ExtractedInvoice.client_id == client_id)
    if status_filter:
        sf = status_filter.strip().upper()
        q = q.filter(Document.status == sf)

    total = q.count()
    rows = (
        q.order_by(ExtractedInvoice.is_verified.asc(), Document.uploaded_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = [_to_review_out(inv, doc, client) for inv, doc, client in rows]
    return ReviewQueueResponse(total=total, limit=limit, offset=offset, items=items)


@router.patch("/invoices/{invoice_id}/verify", response_model=ReviewInvoiceOut)
def verify_invoice(
    invoice_id: str,
    payload: VerifyInvoiceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(ExtractedInvoice, Document, Client)
        .join(Document, ExtractedInvoice.document_id == Document.id)
        .join(Client, ExtractedInvoice.client_id == Client.id)
        .filter(
            ExtractedInvoice.id == invoice_id,
            ExtractedInvoice.firm_id == current_user.firm_id,
        )
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    inv, doc, client = row
    gstin = normalize_gstin(payload.supplier_gstin) or None
    invoice_no = payload.invoice_no.strip() if payload.invoice_no and payload.invoice_no.strip() else None

    taxable = Decimal(str(payload.taxable_value)).quantize(Decimal("0.01"))
    cgst = Decimal(str(payload.cgst)).quantize(Decimal("0.01"))
    sgst = Decimal(str(payload.sgst)).quantize(Decimal("0.01"))
    igst = Decimal(str(payload.igst)).quantize(Decimal("0.01"))
    total = Decimal(str(payload.grand_total)).quantize(Decimal("0.01"))

    flags = validate_invoice_fields(
        supplier_gstin=gstin,
        invoice_no=invoice_no,
        taxable_value=taxable,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        grand_total=total,
        confidence_score=doc.confidence_score,
    )

    inv.supplier_name = payload.supplier_name.strip() if payload.supplier_name else None
    inv.supplier_gstin = gstin
    inv.invoice_no = invoice_no
    inv.invoice_date = payload.invoice_date.strip() if payload.invoice_date else None
    inv.hsn_sac = payload.hsn_sac.strip() if payload.hsn_sac else None
    inv.taxable_value = taxable
    inv.cgst = cgst
    inv.sgst = sgst
    inv.igst = igst
    inv.grand_total = total
    inv.validation_flags = flags
    inv.is_verified = True
    inv.verified_by = current_user.id
    inv.verified_at = datetime.now(timezone.utc)
    doc.status = "VERIFIED"

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another invoice with the same supplier GSTIN and invoice number already exists for this client",
        )

    db.refresh(inv)
    db.refresh(doc)
    return _to_review_out(inv, doc, client)


@router.delete("/invoices/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(
    invoice_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = (
        db.query(ExtractedInvoice)
        .filter(
            ExtractedInvoice.id == invoice_id,
            ExtractedInvoice.firm_id == current_user.firm_id,
        )
        .first()
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    doc = db.query(Document).filter(Document.id == inv.document_id, Document.firm_id == current_user.firm_id).first()
    storage_key = doc.storage_key if doc else None

    if doc is not None:
        db.delete(doc)  # cascades to ExtractedInvoice
    else:
        db.delete(inv)
    db.commit()

    if storage_key:
        try:
            storage.delete_object(storage_key)
        except Exception:
            pass
