from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


# ---------- Auth & Firm ----------

class RegisterFirmRequest(BaseModel):
    firm_name: str = Field(min_length=2, max_length=200)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    firm_id: str
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class FirmOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    firm_name: str
    ca_email: str
    plan_tier: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    firm: FirmOut


# ---------- Clients ----------

class ClientCreate(BaseModel):
    business_name: str = Field(min_length=1, max_length=200)
    gstin: str | None = Field(default=None, max_length=15)
    contact_name: str | None = Field(default=None, max_length=150)
    contact_phone: str | None = Field(default=None, max_length=20)
    filing_cycle: Literal["monthly", "quarterly"] = "monthly"
    chase_enabled: bool = True

    @field_validator("gstin", mode="before")
    @classmethod
    def _clean_gstin(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = "".join(str(v).split()).upper()
        return cleaned or None


class ClientUpdate(BaseModel):
    business_name: str | None = Field(default=None, min_length=1, max_length=200)
    gstin: str | None = Field(default=None, max_length=15)
    contact_name: str | None = Field(default=None, max_length=150)
    contact_phone: str | None = Field(default=None, max_length=20)
    filing_cycle: Literal["monthly", "quarterly"] | None = None
    chase_enabled: bool | None = None

    @field_validator("gstin", mode="before")
    @classmethod
    def _clean_gstin(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = "".join(str(v).split()).upper()
        return cleaned or None


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    firm_id: str
    business_name: str
    gstin: str | None
    contact_name: str | None
    contact_phone: str | None
    filing_cycle: str
    magic_token: str
    chase_enabled: bool
    created_at: datetime


class BulkImportResult(BaseModel):
    created_count: int
    skipped_count: int
    errors: list[str]
    clients: list[ClientOut]


# ---------- Vision Extraction Contract ----------

class InvoiceExtractionResult(BaseModel):
    supplier_name: str | None = None
    supplier_gstin: str | None = None
    invoice_no: str | None = None
    invoice_date: str | None = None
    hsn_sac: str | None = None
    taxable_value: Decimal = Decimal("0.00")
    cgst: Decimal = Decimal("0.00")
    sgst: Decimal = Decimal("0.00")
    igst: Decimal = Decimal("0.00")
    grand_total: Decimal = Decimal("0.00")
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)


# ---------- Magic Upload Intake ----------

class MagicLinkInfoOut(BaseModel):
    firm_name: str
    client_name: str
    client_gstin: str | None
    filing_cycle: str


class MagicUploadFileResult(BaseModel):
    filename: str
    document_id: str | None = None
    invoice_id: str | None = None
    status: str  # EXTRACTED | FLAGGED | DUPLICATE_SKIPPED | UNSUPPORTED_FILE | FAILED
    validation_flags: list[str] = Field(default_factory=list)
    detail: str | None = None


class MagicUploadResponse(BaseModel):
    filing_month: str
    client_name: str
    accepted_count: int
    duplicate_count: int
    rejected_count: int
    results: list[MagicUploadFileResult]


# ---------- Dashboard & Review Queue ----------

class ClientFilingRowOut(BaseModel):
    client_id: str
    business_name: str
    gstin: str | None
    contact_phone: str | None
    magic_token: str
    chase_enabled: bool
    uploaded_count: int
    flagged_count: int
    verified_count: int
    pending_count: int
    last_chase_sent_at: datetime | None


class DashboardSummaryOut(BaseModel):
    filing_month: str
    total_clients: int
    clients_with_uploads: int
    clients_uploaded_pct: float
    pending_review_count: int
    verified_count: int
    clients: list[ClientFilingRowOut]


class ReviewInvoiceOut(BaseModel):
    id: str
    document_id: str
    client_id: str
    client_name: str
    filing_month: str
    original_filename: str
    mime_type: str
    source: str
    document_status: str
    confidence_score: float | None
    presigned_url: str

    supplier_name: str | None
    supplier_gstin: str | None
    invoice_no: str | None
    invoice_date: str | None
    hsn_sac: str | None

    taxable_value: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    grand_total: Decimal

    validation_flags: list[str]
    is_verified: bool
    verified_by: str | None
    verified_at: datetime | None
    uploaded_at: datetime


class ReviewQueueResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ReviewInvoiceOut]


class VerifyInvoiceRequest(BaseModel):
    supplier_name: str | None = None
    supplier_gstin: str | None = None
    invoice_no: str | None = None
    invoice_date: str | None = None
    hsn_sac: str | None = None
    taxable_value: Decimal = Decimal("0.00")
    cgst: Decimal = Decimal("0.00")
    sgst: Decimal = Decimal("0.00")
    igst: Decimal = Decimal("0.00")
    grand_total: Decimal = Decimal("0.00")


# ---------- Monthly Chase ----------

class ChaseTriggerRequest(BaseModel):
    filing_month: str
    reminder_day: Literal[1, 5, 8] = 1
    client_ids: list[str] = Field(default_factory=list)


class ChaseTriggerResponse(BaseModel):
    filing_month: str
    reminder_day: int
    sent_count: int
    skipped_uploaded: int
    skipped_already_chased: int
    sent_client_ids: list[str]
