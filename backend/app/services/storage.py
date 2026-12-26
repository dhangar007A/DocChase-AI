"""Private object storage service with Cloudflare R2 (boto3) and local dev fallback.

Also provides magic-byte upload validation (never trusting filename extensions alone)
and HMAC-signed, short-lived (15-min) download URLs for local storage.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import boto3
from botocore.client import Config

from app.config import get_settings

MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB

ALLOWED_TYPES: dict[str, tuple[str, str]] = {
    # mime_type -> (extension, kind)
    "application/pdf": ("pdf", "pdf"),
    "image/jpeg": ("jpg", "image"),
    "image/png": ("png", "image"),
    "image/webp": ("webp", "image"),
}

_SAFE_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def is_valid_filing_month(value: str) -> bool:
    return bool(_SAFE_MONTH_RE.match(value.strip()))


def detect_mime_from_magic_bytes(data: bytes) -> str | None:
    """Sniff file type from magic bytes rather than trusting extension/Content-Type."""
    if len(data) < 12:
        return None
    if data[:4] == b"%PDF":
        return "application/pdf"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_upload_bytes(data: bytes) -> tuple[str, str]:
    """Validate file size (<= 15 MB) and magic bytes. Returns (mime_type, ext)."""
    if len(data) == 0:
        raise ValueError("Empty file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds 15 MB limit")
    mime_type = detect_mime_from_magic_bytes(data)
    if mime_type is None or mime_type not in ALLOWED_TYPES:
        raise ValueError("Unsupported file format (allowed: PDF, JPG, PNG, WebP)")
    ext, _ = ALLOWED_TYPES[mime_type]
    return mime_type, ext


def build_storage_key(firm_id: str, client_id: str, filing_month: str, ext: str) -> str:
    return f"firms/{firm_id}/clients/{client_id}/{filing_month}/{uuid.uuid4()}.{ext}"


def _local_root() -> Path:
    root = Path(get_settings().LOCAL_STORAGE_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _resolve_local_path(storage_key: str) -> Path:
    root = _local_root()
    target = (root / storage_key).resolve()
    if not str(target).startswith(str(root)):
        raise ValueError("Invalid storage key path traversal attempt")
    return target


def _sign_local_key(storage_key: str, expires_at: int) -> str:
    secret = get_settings().SECRET_KEY.encode("utf-8")
    msg = f"{storage_key}:{expires_at}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def verify_local_signature(storage_key: str, expires_at: int, signature: str) -> bool:
    if int(time.time()) > expires_at:
        return False
    expected = _sign_local_key(storage_key, expires_at)
    return hmac.compare_digest(expected, signature)


def _r2_client():
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.R2_ENDPOINT_URL,
        aws_access_key_id=settings.R2_ACCESS_KEY_ID,
        aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
        config=Config(signature_version="s3v4"),
        region_name="auto",
    )


def upload_bytes(storage_key: str, data: bytes, mime_type: str) -> None:
    settings = get_settings()
    if settings.STORAGE_BACKEND == "r2":
        client = _r2_client()
        client.put_object(
            Bucket=settings.R2_BUCKET_NAME,
            Key=storage_key,
            Body=data,
            ContentType=mime_type,
        )
        return

    path = _resolve_local_path(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def download_bytes(storage_key: str) -> bytes:
    settings = get_settings()
    if settings.STORAGE_BACKEND == "r2":
        client = _r2_client()
        resp = client.get_object(Bucket=settings.R2_BUCKET_NAME, Key=storage_key)
        return resp["Body"].read()

    path = _resolve_local_path(storage_key)
    return path.read_bytes()


def delete_object(storage_key: str) -> None:
    settings = get_settings()
    if settings.STORAGE_BACKEND == "r2":
        client = _r2_client()
        client.delete_object(Bucket=settings.R2_BUCKET_NAME, Key=storage_key)
        return

    path = _resolve_local_path(storage_key)
    if path.exists():
        path.unlink()


def generate_presigned_url(storage_key: str, expires_in: int | None = None) -> str:
    settings = get_settings()
    ttl = expires_in if expires_in is not None else settings.PRESIGNED_URL_EXPIRE_SECONDS
    if settings.STORAGE_BACKEND == "r2":
        client = _r2_client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.R2_BUCKET_NAME, "Key": storage_key},
            ExpiresIn=ttl,
        )

    expires_at = int(time.time()) + ttl
    sig = _sign_local_key(storage_key, expires_at)
    encoded_key = quote(storage_key, safe="")
    return f"/api/files/local?key={encoded_key}&exp={expires_at}&sig={sig}"
