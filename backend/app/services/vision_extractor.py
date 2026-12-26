"""Vision LLM invoice extraction service with Pillow preprocessing & mock mode.

- Images (JPEG/PNG/WebP) are converted to RGB, resized to max width 1600px (LANCZOS),
  and re-encoded as JPEG quality 85 to cut Vision token spend by ~60%.
- PDFs are passed natively to Gemini Flash.
- When MOCK_EXTRACTION=true (local dev / CI), deterministic mock invoices are returned
  so the full pipeline can be exercised without live API keys.
"""

from __future__ import annotations

import hashlib
import io
import logging
import time
from decimal import Decimal

from PIL import Image

from app.config import get_settings
from app.schemas import InvoiceExtractionResult
from app.services.gst_validator import compute_gstin_check_char

logger = logging.getLogger(__name__)

MAX_IMAGE_WIDTH = 1600
JPEG_QUALITY = 85
RETRY_BACKOFF_SECONDS = (2, 6, 15)

EXTRACTION_PROMPT = """You are an expert Indian GST accounting clerk.
Extract the tax invoice header and totals from this document into the requested JSON schema.
Rules:
- Normalize invoice_date to YYYY-MM-DD when legible; otherwise null.
- Strip all spaces from supplier_gstin and return uppercase (15 characters).
- Return 0.00 for absent tax components (e.g., return igst=0.00 on intra-state CGST+SGST bills).
- Never guess illegible digits: lower confidence_score (0.0 to 1.0) instead.
- Return grand_total exactly as printed on the invoice; do NOT recompute or alter it.
"""


def preprocess_for_vision(data: bytes, mime_type: str) -> tuple[bytes, str]:
    """Resize oversized images to <= 1600px wide JPEG q=85; pass PDFs through unchanged."""
    if mime_type == "application/pdf":
        return data, mime_type

    with Image.open(io.BytesIO(data)) as img:
        rgb = img.convert("RGB")
        if rgb.width > MAX_IMAGE_WIDTH:
            new_height = max(1, int(rgb.height * (MAX_IMAGE_WIDTH / rgb.width)))
            rgb = rgb.resize((MAX_IMAGE_WIDTH, new_height), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        rgb.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return out.getvalue(), "image/jpeg"


def _valid_mock_gstin(prefix14: str) -> str:
    return prefix14 + compute_gstin_check_char(prefix14)


def _mock_extract(filename: str) -> InvoiceExtractionResult:
    """Deterministic mock extractor for local dev and automated testing."""
    lower = (filename or "").lower()
    valid_gstin = _valid_mock_gstin("27AABCU9603R1Z")
    digest = hashlib.sha256(lower.encode("utf-8")).hexdigest()[:6].upper()

    if "mismatch" in lower:
        return InvoiceExtractionResult(
            supplier_name="Bharat Steel Works",
            supplier_gstin=valid_gstin,
            invoice_no=f"INV-MM-{digest}",
            invoice_date="2026-12-10",
            hsn_sac="7208",
            taxable_value=Decimal("10000.00"),
            cgst=Decimal("900.00"),
            sgst=Decimal("900.00"),
            igst=Decimal("0.00"),
            grand_total=Decimal("11850.00"),  # intentional ₹50 mismatch
            confidence_score=0.92,
        )

    if "badgstin" in lower:
        return InvoiceExtractionResult(
            supplier_name="Metro Packaging Co",
            supplier_gstin="27AABCU9603R1Z0",  # invalid checksum
            invoice_no=f"INV-BG-{digest}",
            invoice_date="2026-12-12",
            hsn_sac="4819",
            taxable_value=Decimal("2000.00"),
            cgst=Decimal("180.00"),
            sgst=Decimal("180.00"),
            igst=Decimal("0.00"),
            grand_total=Decimal("2360.00"),
            confidence_score=0.88,
        )

    if "interstate" in lower:
        return InvoiceExtractionResult(
            supplier_name="Deccan Logistics Pvt Ltd",
            supplier_gstin=_valid_mock_gstin("29AAACB1234F1Z"),
            invoice_no=f"INV-IG-{digest}",
            invoice_date="2026-12-14",
            hsn_sac="9965",
            taxable_value=Decimal("5000.00"),
            cgst=Decimal("0.00"),
            sgst=Decimal("0.00"),
            igst=Decimal("900.00"),
            grand_total=Decimal("5900.00"),
            confidence_score=0.95,
        )

    return InvoiceExtractionResult(
        supplier_name="Apex Industrial Supplies Pvt Ltd",
        supplier_gstin=valid_gstin,
        invoice_no=f"INV-{digest}",
        invoice_date="2026-12-14",
        hsn_sac="8471",
        taxable_value=Decimal("10000.00"),
        cgst=Decimal("900.00"),
        sgst=Decimal("900.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("11800.00"),
        confidence_score=0.96,
    )


def _is_retryable_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(code in msg for code in ("429", "500", "502", "503", "504", "rate limit", "unavailable", "deadline"))


def _gemini_extract(processed_bytes: bytes, mime_type: str) -> InvoiceExtractionResult:
    from google import genai
    from google.genai import types

    settings = get_settings()
    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY must be set when MOCK_EXTRACTION=false")

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    last_err: Exception | None = None

    for attempt in range(len(RETRY_BACKOFF_SECONDS) + 1):
        try:
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=[
                    types.Part.from_bytes(data=processed_bytes, mime_type=mime_type),
                    EXTRACTION_PROMPT,
                ],
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                    response_schema=InvoiceExtractionResult,
                ),
            )
            if not response.text:
                raise RuntimeError("Gemini returned empty extraction response")
            return InvoiceExtractionResult.model_validate_json(response.text)
        except Exception as exc:
            last_err = exc
            if attempt < len(RETRY_BACKOFF_SECONDS) and _is_retryable_error(exc):
                delay = RETRY_BACKOFF_SECONDS[attempt]
                logger.warning("Gemini extraction failed (attempt %d), retrying in %ds: %s", attempt + 1, delay, exc)
                time.sleep(delay)
                continue
            raise

    raise RuntimeError(f"Gemini extraction exhausted retries: {last_err}")


def extract_invoice_data(data: bytes, mime_type: str, original_filename: str = "") -> InvoiceExtractionResult:
    """Preprocess document bytes and extract structured GST invoice fields."""
    settings = get_settings()
    processed_bytes, processed_mime = preprocess_for_vision(data, mime_type)

    if settings.MOCK_EXTRACTION:
        return _mock_extract(original_filename)

    return _gemini_extract(processed_bytes, processed_mime)
