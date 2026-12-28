import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Client, Document, User
from app.schemas import ChaseTriggerRequest, ChaseTriggerResponse
from app.security import get_current_user, verify_meta_signature
from app.services import storage
from app.workers.tasks import (
    execute_chase,
    previous_filing_month,
    process_whatsapp_media_task,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks", "chase"])


def _normalize_phone_digits(phone: str | None) -> str:
    if not phone:
        return ""
    return re.sub(r"\D", "", phone)


def _find_client_by_phone(db: Session, sender_phone: str) -> Client | None:
    sender_digits = _normalize_phone_digits(sender_phone)
    if not sender_digits:
        return None
    suffix10 = sender_digits[-10:] if len(sender_digits) >= 10 else sender_digits
    candidates = db.query(Client).filter(Client.contact_phone.isnot(None)).all()
    for c in candidates:
        c_digits = _normalize_phone_digits(c.contact_phone)
        if c_digits == sender_digits or (len(suffix10) == 10 and c_digits.endswith(suffix10)):
            return c
    return None


@router.get("/api/webhooks/whatsapp", response_class=PlainTextResponse)
def verify_whatsapp_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
):
    settings = get_settings()
    if hub_mode == "subscribe" and hub_verify_token == settings.META_VERIFY_TOKEN:
        return PlainTextResponse(content=hub_challenge, status_code=status.HTTP_200_OK)
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Webhook verification failed")


@router.post("/api/webhooks/whatsapp")
async def receive_whatsapp_webhook(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    raw_body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")

    if not verify_meta_signature(raw_body, signature, settings.META_APP_SECRET):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook signature")

    try:
        payload = await request.json()
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload")
    queued = 0
    duplicates = 0
    ignored = 0

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []):
                wamid = msg.get("id")
                sender = msg.get("from", "")
                msg_type = msg.get("type", "")

                if not wamid or msg_type not in {"image", "document"}:
                    ignored += 1
                    continue

                # Idempotency check on wamid
                if db.query(Document.id).filter(Document.wa_message_id == wamid).first() is not None:
                    duplicates += 1
                    continue

                client = _find_client_by_phone(db, sender)
                if client is None:
                    ignored += 1
                    continue

                media_obj = msg.get(msg_type, {}) or {}
                media_id = media_obj.get("id")
                if not media_id:
                    ignored += 1
                    continue

                filing_month = previous_filing_month()
                mime_type = media_obj.get("mime_type", "application/octet-stream")
                filename = media_obj.get("filename") or f"whatsapp_{media_id}"

                doc = Document(
                    firm_id=client.firm_id,
                    client_id=client.id,
                    filing_month=filing_month,
                    storage_key=f"pending/whatsapp/{media_id}",
                    original_filename=filename[:255],
                    mime_type=mime_type[:100],
                    source="whatsapp",
                    wa_message_id=wamid,
                    status="QUEUED",
                )
                db.add(doc)
                try:
                    db.commit()
                    db.refresh(doc)
                except IntegrityError:
                    db.rollback()
                    duplicates += 1
                    continue

                # Non-blocking enqueue to Celery worker
                try:
                    process_whatsapp_media_task.delay(doc.id, media_id, sender)
                except Exception as exc:
                    logger.warning("Celery enqueue failed for document=%s: %s", doc.id, exc)
                queued += 1

    return {"status": "ok", "queued": queued, "duplicates": duplicates, "ignored": ignored}


@router.post("/api/chase/trigger", response_model=ChaseTriggerResponse)
def trigger_chase_reminders(
    payload: ChaseTriggerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not storage.is_valid_filing_month(payload.filing_month):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="filing_month must be in YYYY-MM format",
        )
    result = execute_chase(
        db,
        filing_month=payload.filing_month,
        reminder_day=payload.reminder_day,
        firm_id=current_user.firm_id,
        client_ids=payload.client_ids or None,
    )
    return ChaseTriggerResponse(**result)
