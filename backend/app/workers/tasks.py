"""Celery background tasks for invoice extraction & monthly WhatsApp chasing."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import ChaseLog, Client, Document, Firm
from app.security import decrypt_secret
from app.services import storage, whatsapp_client
from app.services.pipeline import process_document
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

SCHEDULED_REMINDER_DAYS = {1, 5, 8}


def previous_filing_month(now: datetime | None = None) -> str:
    ref = now or datetime.now(timezone.utc)
    if ref.month == 1:
        return f"{ref.year - 1}-12"
    return f"{ref.year}-{ref.month - 1:02d}"


def _firm_whatsapp_token(firm: Firm) -> str:
    if not firm.whatsapp_access_token_enc:
        return ""
    try:
        return decrypt_secret(firm.whatsapp_access_token_enc)
    except Exception as exc:
        logger.warning("Failed to decrypt WhatsApp token for firm=%s: %s", firm.id, exc)
        return ""


@celery_app.task(name="app.workers.tasks.process_invoice_document_task")
def process_invoice_document_task(document_id: str) -> dict:
    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc is None:
            return {"status": "not_found", "document_id": document_id}
        doc, invoice, is_dup = process_document(db, doc)
        return {
            "status": "duplicate" if is_dup else doc.status,
            "document_id": doc.id,
            "invoice_id": invoice.id if invoice else None,
        }
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.process_whatsapp_media_task")
def process_whatsapp_media_task(document_id: str, media_id: str, sender_phone: str) -> dict:
    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc is None:
            return {"status": "not_found", "document_id": document_id}

        firm = db.query(Firm).filter(Firm.id == doc.firm_id).first()
        if firm is None:
            doc.status = "FAILED"
            doc.error_message = "Associated firm not found"
            db.commit()
            return {"status": "failed", "document_id": document_id}

        access_token = _firm_whatsapp_token(firm)
        try:
            raw_bytes, _ = whatsapp_client.download_media(media_id, access_token)
            mime_type, ext = storage.validate_upload_bytes(raw_bytes)
        except Exception as exc:
            doc.status = "FAILED"
            doc.error_message = str(exc)[:1000]
            db.commit()
            return {"status": "failed", "document_id": document_id, "error": str(exc)}

        storage_key = storage.build_storage_key(doc.firm_id, doc.client_id, doc.filing_month, ext)
        storage.upload_bytes(storage_key, raw_bytes, mime_type)

        doc.storage_key = storage_key
        doc.mime_type = mime_type
        doc.original_filename = f"whatsapp_{media_id}.{ext}"
        db.commit()
        db.refresh(doc)

        doc, invoice, is_dup = process_document(db, doc, raw_bytes=raw_bytes)

        if firm.whatsapp_phone_id and access_token:
            reply_text = (
                f"This invoice appears to be a duplicate for {doc.filing_month} and was skipped."
                if is_dup
                else f"Received! Processing invoice for {doc.filing_month}."
            )
            whatsapp_client.send_text_message(
                firm.whatsapp_phone_id,
                access_token,
                sender_phone,
                reply_text,
            )

        return {
            "status": "duplicate" if is_dup else doc.status,
            "document_id": doc.id,
            "invoice_id": invoice.id if invoice else None,
        }
    finally:
        db.close()


def execute_chase(
    db: Session,
    *,
    filing_month: str,
    reminder_day: int,
    firm_id: str | None = None,
    client_ids: list[str] | None = None,
) -> dict:
    """Idempotently send WhatsApp reminders to pending clients for filing_month."""
    q = db.query(Client).filter(Client.chase_enabled.is_(True), Client.contact_phone.isnot(None))
    if firm_id:
        q = q.filter(Client.firm_id == firm_id)
    if client_ids:
        q = q.filter(Client.id.in_(client_ids))

    candidates = q.all()
    sent_count = 0
    skipped_uploaded = 0
    skipped_already_chased = 0
    sent_client_ids: list[str] = []

    firm_cache: dict[str, Firm | None] = {}

    for client in candidates:
        has_upload = (
            db.query(Document.id)
            .filter(Document.client_id == client.id, Document.filing_month == filing_month)
            .first()
            is not None
        )
        if has_upload:
            skipped_uploaded += 1
            continue

        already_chased = (
            db.query(ChaseLog.id)
            .filter(
                ChaseLog.client_id == client.id,
                ChaseLog.filing_month == filing_month,
                ChaseLog.reminder_day == reminder_day,
            )
            .first()
            is not None
        )
        if already_chased:
            skipped_already_chased += 1
            continue

        if client.firm_id not in firm_cache:
            firm_cache[client.firm_id] = db.query(Firm).filter(Firm.id == client.firm_id).first()
        firm = firm_cache[client.firm_id]
        if firm is None:
            continue

        token = _firm_whatsapp_token(firm)
        magic_url = f"/upload/{client.magic_token}"
        wamid = whatsapp_client.send_chase_template(
            phone_number_id=firm.whatsapp_phone_id or "",
            access_token=token,
            to_phone=client.contact_phone or "",
            client_name=client.business_name,
            filing_month=filing_month,
            magic_url=magic_url,
        )

        log = ChaseLog(
            client_id=client.id,
            filing_month=filing_month,
            reminder_day=reminder_day,
            wa_message_id=wamid,
            delivery_status="SENT",
        )
        db.add(log)
        try:
            db.commit()
            sent_count += 1
            sent_client_ids.append(client.id)
        except IntegrityError:
            db.rollback()
            skipped_already_chased += 1

    return {
        "filing_month": filing_month,
        "reminder_day": reminder_day,
        "sent_count": sent_count,
        "skipped_uploaded": skipped_uploaded,
        "skipped_already_chased": skipped_already_chased,
        "sent_client_ids": sent_client_ids,
    }


@celery_app.task(name="app.workers.tasks.run_monthly_chase_task")
def run_monthly_chase_task(filing_month: str | None = None, reminder_day: int | None = None) -> dict:
    now = datetime.now(timezone.utc)
    day = reminder_day if reminder_day is not None else now.day
    if reminder_day is None and day not in SCHEDULED_REMINDER_DAYS:
        return {"status": "skipped_not_reminder_day", "day": day}

    target_month = filing_month or previous_filing_month(now)
    db = SessionLocal()
    try:
        return execute_chase(db, filing_month=target_month, reminder_day=day)
    finally:
        db.close()
