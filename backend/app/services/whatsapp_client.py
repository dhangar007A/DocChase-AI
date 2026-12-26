"""Meta WhatsApp Cloud API client for media download & template/text replies."""

from __future__ import annotations

import logging
import uuid

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


def _graph_base_url() -> str:
    version = get_settings().META_GRAPH_API_VERSION
    return f"https://graph.facebook.com/{version}"


def download_media(media_id: str, access_token: str) -> tuple[bytes, str]:
    """Resolve a Meta media_id to its temporary URL and download raw bytes."""
    headers = {"Authorization": f"Bearer {access_token}"}
    with httpx.Client(timeout=20.0) as client:
        meta_resp = client.get(f"{_graph_base_url()}/{media_id}", headers=headers)
        meta_resp.raise_for_status()
        meta_json = meta_resp.json()
        media_url = meta_json.get("url")
        mime_type = meta_json.get("mime_type", "application/octet-stream")
        if not media_url:
            raise RuntimeError(f"Meta Graph API did not return a URL for media_id={media_id}")

        file_resp = client.get(media_url, headers=headers)
        file_resp.raise_for_status()
        return file_resp.content, mime_type


def send_text_message(
    phone_number_id: str,
    access_token: str,
    to_phone: str,
    body: str,
) -> str | None:
    """Send a free-form WhatsApp text message (within the 24h customer service window)."""
    settings = get_settings()
    if settings.MOCK_EXTRACTION and not access_token:
        return f"mock_wamid_{uuid.uuid4().hex[:12]}"

    url = f"{_graph_base_url()}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone.lstrip("+"),
        "type": "text",
        "text": {"body": body},
    }
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            messages = resp.json().get("messages", [])
            return messages[0].get("id") if messages else None
    except Exception as exc:
        logger.warning("Failed to send WhatsApp text reply to %s: %s", to_phone, exc)
        return None


def send_chase_template(
    phone_number_id: str,
    access_token: str,
    to_phone: str,
    client_name: str,
    filing_month: str,
    magic_url: str,
    template_name: str = "docchase_monthly_reminder",
) -> str:
    """Send a Meta-approved WhatsApp utility template reminder."""
    settings = get_settings()
    if settings.MOCK_EXTRACTION or not access_token or not phone_number_id:
        logger.info(
            "Mock WhatsApp chase sent to=%s client=%s month=%s",
            to_phone,
            client_name,
            filing_month,
        )
        return f"mock_chase_{uuid.uuid4().hex[:12]}"

    url = f"{_graph_base_url()}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone.lstrip("+"),
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": "en"},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": client_name},
                        {"type": "text", "text": filing_month},
                        {"type": "text", "text": magic_url},
                    ],
                }
            ],
        },
    }
    headers = {"Authorization": f"Bearer {access_token}"}
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        messages = resp.json().get("messages", [])
        return messages[0].get("id") if messages else f"wa_{uuid.uuid4().hex[:12]}"
