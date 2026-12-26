import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Firm(Base):
    __tablename__ = "firms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    firm_name: Mapped[str] = mapped_column(String(200), nullable=False)
    ca_email: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    whatsapp_phone_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    whatsapp_access_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan_tier: Mapped[str] = mapped_column(String(30), nullable=False, default="starter")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    users: Mapped[list["User"]] = relationship(back_populates="firm", cascade="all, delete-orphan")
    clients: Mapped[list["Client"]] = relationship(back_populates="firm", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_firm_id", "firm_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    firm_id: Mapped[str] = mapped_column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="admin")  # admin | staff
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    firm: Mapped["Firm"] = relationship(back_populates="users")


class Client(Base):
    __tablename__ = "clients"
    __table_args__ = (
        Index("ix_clients_firm_phone", "firm_id", "contact_phone"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    firm_id: Mapped[str] = mapped_column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False)
    business_name: Mapped[str] = mapped_column(String(200), nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    filing_cycle: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly")  # monthly | quarterly
    magic_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    chase_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    firm: Mapped["Firm"] = relationship(back_populates="clients")
    documents: Mapped[list["Document"]] = relationship(back_populates="client", cascade="all, delete-orphan")
    invoices: Mapped[list["ExtractedInvoice"]] = relationship(back_populates="client", cascade="all, delete-orphan")
    chase_logs: Mapped[list["ChaseLog"]] = relationship(back_populates="client", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_client_month", "client_id", "filing_month"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    firm_id: Mapped[str] = mapped_column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False)
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    filing_month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="web")  # whatsapp | web
    wa_message_id: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="QUEUED"
    )  # QUEUED | PROCESSING | EXTRACTED | FLAGGED | VERIFIED | FAILED
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    client: Mapped["Client"] = relationship(back_populates="documents")
    extracted_invoice: Mapped["ExtractedInvoice | None"] = relationship(
        back_populates="document", uselist=False, cascade="all, delete-orphan"
    )


class ExtractedInvoice(Base):
    __tablename__ = "extracted_invoices"
    __table_args__ = (
        UniqueConstraint("document_id", name="uq_extracted_invoice_document"),
        UniqueConstraint("client_id", "supplier_gstin", "invoice_no", name="uq_client_supplier_invoice"),
        Index("ix_extracted_invoices_firm_month_verified", "firm_id", "filing_month", "is_verified"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    firm_id: Mapped[str] = mapped_column(String(36), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False)
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    filing_month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM

    supplier_name: Mapped[str | None] = mapped_column(String(250), nullable=True)
    supplier_gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    invoice_no: Mapped[str | None] = mapped_column(String(100), nullable=True)
    invoice_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    hsn_sac: Mapped[str | None] = mapped_column(String(20), nullable=True)

    taxable_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    grand_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))

    validation_flags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    document: Mapped["Document"] = relationship(back_populates="extracted_invoice")
    client: Mapped["Client"] = relationship(back_populates="invoices")


class ChaseLog(Base):
    __tablename__ = "chase_logs"
    __table_args__ = (
        UniqueConstraint("client_id", "filing_month", "reminder_day", name="uq_chase_client_month_day"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    filing_month: Mapped[str] = mapped_column(String(7), nullable=False)
    reminder_day: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 | 5 | 8
    wa_message_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(30), nullable=False, default="SENT")
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    client: Mapped["Client"] = relationship(back_populates="chase_logs")
