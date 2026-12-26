"""End-to-end invoice document processing pipeline.

Shared by both synchronous local-dev intake and async Celery workers:
1. Downloads raw bytes (if not already provided)
2. Calls Vision LLM extractor (or mock mode)
3. Normalizes GSTIN & invoice number
4. Checks duplicate (client_id, supplier_gstin, invoice_no)
5. Runs deterministic Indian GST validation
6. Persists ExtractedInvoice and updates Document.status (EXTRACTED / FLAGGED / FAILED)
"""

from __future__ import annotations

import json
import logging
import time
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Document, ExtractedInvoice
from app.services import storage
from app.services.gst_validator import MIN_CONFIDENCE, normalize_gstin, validate_invoice_fields
from app.services.vision_extractor import extract_invoice_data

logger = logging.getLogger(__name__)


def process_document(
    db: Session,
    document: Document,
    raw_bytes: bytes | None = None,
) -> tuple[Document, ExtractedInvoice | None, bool]:
    """Process a Document row and persist its ExtractedInvoice.

    Returns (document, extracted_invoice_or_none, is_duplicate).
    """
    start = time.perf_counter()
    document.status = "PROCESSING"
    document.error_message = None
    db.flush()

    try:
        data = raw_bytes if raw_bytes is not None else storage.download_bytes(document.storage_key)
        extracted = extract_invoice_data(data, document.mime_type, document.original_filename)
    except Exception as exc:
        document.status = "FAILED"
        document.error_message = str(exc)[:1000]
        db.commit()
        db.refresh(document)
        logger.error(
            json.dumps(
                {
                    "event": "document_processing_failed",
                    "document_id": document.id,
                    "firm_id": document.firm_id,
                    "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                    "error": str(exc),
                }
            )
        )
        return document, None, False

    gstin = normalize_gstin(extracted.supplier_gstin) or None
    invoice_no = extracted.invoice_no.strip() if extracted.invoice_no and extracted.invoice_no.strip() else None

    if gstin and invoice_no:
        existing = (
            db.query(ExtractedInvoice)
            .filter(
                ExtractedInvoice.client_id == document.client_id,
                ExtractedInvoice.supplier_gstin == gstin,
                ExtractedInvoice.invoice_no == invoice_no,
                ExtractedInvoice.document_id != document.id,
            )
            .first()
        )
        if existing is not None:
            document.status = "FAILED"
            document.confidence_score = extracted.confidence_score
            document.error_message = f"DUPLICATE_INVOICE: matches existing invoice {invoice_no} ({gstin})"
            db.commit()
            db.refresh(document)
            logger.info(
                json.dumps(
                    {
                        "event": "document_duplicate_skipped",
                        "document_id": document.id,
                        "firm_id": document.firm_id,
                        "invoice_no": invoice_no,
                        "supplier_gstin": gstin,
                    }
                )
            )
            return document, None, True

    flags = validate_invoice_fields(
        supplier_gstin=gstin,
        invoice_no=invoice_no,
        taxable_value=extracted.taxable_value,
        cgst=extracted.cgst,
        sgst=extracted.sgst,
        igst=extracted.igst,
        grand_total=extracted.grand_total,
        confidence_score=extracted.confidence_score,
    )

    invoice = ExtractedInvoice(
        document_id=document.id,
        firm_id=document.firm_id,
        client_id=document.client_id,
        filing_month=document.filing_month,
        supplier_name=extracted.supplier_name.strip() if extracted.supplier_name else None,
        supplier_gstin=gstin,
        invoice_no=invoice_no,
        invoice_date=extracted.invoice_date.strip() if extracted.invoice_date else None,
        hsn_sac=extracted.hsn_sac.strip() if extracted.hsn_sac else None,
        taxable_value=Decimal(str(extracted.taxable_value)).quantize(Decimal("0.01")),
        cgst=Decimal(str(extracted.cgst)).quantize(Decimal("0.01")),
        sgst=Decimal(str(extracted.sgst)).quantize(Decimal("0.01")),
        igst=Decimal(str(extracted.igst)).quantize(Decimal("0.01")),
        grand_total=Decimal(str(extracted.grand_total)).quantize(Decimal("0.01")),
        validation_flags=flags,
        is_verified=False,
    )
    db.add(invoice)

    document.confidence_score = extracted.confidence_score
    document.status = "FLAGGED" if (flags or extracted.confidence_score < MIN_CONFIDENCE) else "EXTRACTED"

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        document = db.query(Document).filter(Document.id == document.id).first() or document
        document.status = "FAILED"
        document.error_message = "DUPLICATE_INVOICE"
        db.commit()
        db.refresh(document)
        return document, None, True

    db.refresh(document)
    db.refresh(invoice)

    logger.info(
        json.dumps(
            {
                "event": "document_processed",
                "document_id": document.id,
                "firm_id": document.firm_id,
                "status": document.status,
                "confidence_score": document.confidence_score,
                "validation_flags": flags,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
            }
        )
    )
    return document, invoice, False
