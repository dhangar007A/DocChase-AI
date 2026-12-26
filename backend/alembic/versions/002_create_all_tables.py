"""create all tables

Revision ID: 002_create_all_tables
Revises: 06dd313ca309
Create Date: 2026-12-26 13:18:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "002_create_all_tables"
down_revision: Union[str, None] = "06dd313ca309"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "firms",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("firm_name", sa.String(length=200), nullable=False),
        sa.Column("ca_email", sa.String(length=200), nullable=False),
        sa.Column("whatsapp_phone_id", sa.String(length=80), nullable=True),
        sa.Column("whatsapp_access_token_enc", sa.Text(), nullable=True),
        sa.Column("plan_tier", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ca_email"),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("firm_id", sa.String(length=36), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=200), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_firm_id", "users", ["firm_id"], unique=False)

    op.create_table(
        "clients",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("firm_id", sa.String(length=36), nullable=False),
        sa.Column("business_name", sa.String(length=200), nullable=False),
        sa.Column("gstin", sa.String(length=15), nullable=True),
        sa.Column("contact_name", sa.String(length=150), nullable=True),
        sa.Column("contact_phone", sa.String(length=20), nullable=True),
        sa.Column("filing_cycle", sa.String(length=20), nullable=False),
        sa.Column("magic_token", sa.String(length=64), nullable=False),
        sa.Column("chase_enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("magic_token"),
    )
    op.create_index("ix_clients_firm_phone", "clients", ["firm_id", "contact_phone"], unique=False)

    op.create_table(
        "documents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("firm_id", sa.String(length=36), nullable=False),
        sa.Column("client_id", sa.String(length=36), nullable=False),
        sa.Column("filing_month", sa.String(length=7), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("wa_message_id", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("wa_message_id"),
    )
    op.create_index("ix_documents_client_month", "documents", ["client_id", "filing_month"], unique=False)

    op.create_table(
        "extracted_invoices",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("firm_id", sa.String(length=36), nullable=False),
        sa.Column("client_id", sa.String(length=36), nullable=False),
        sa.Column("filing_month", sa.String(length=7), nullable=False),
        sa.Column("supplier_name", sa.String(length=250), nullable=True),
        sa.Column("supplier_gstin", sa.String(length=15), nullable=True),
        sa.Column("invoice_no", sa.String(length=100), nullable=True),
        sa.Column("invoice_date", sa.String(length=20), nullable=True),
        sa.Column("hsn_sac", sa.String(length=20), nullable=True),
        sa.Column("taxable_value", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("igst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("grand_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("validation_flags", sa.JSON(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("verified_by", sa.String(length=36), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["firm_id"], ["firms.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", name="uq_extracted_invoice_document"),
        sa.UniqueConstraint("client_id", "supplier_gstin", "invoice_no", name="uq_client_supplier_invoice"),
    )
    op.create_index(
        "ix_extracted_invoices_firm_month_verified",
        "extracted_invoices",
        ["firm_id", "filing_month", "is_verified"],
        unique=False,
    )

    op.create_table(
        "chase_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("client_id", sa.String(length=36), nullable=False),
        sa.Column("filing_month", sa.String(length=7), nullable=False),
        sa.Column("reminder_day", sa.Integer(), nullable=False),
        sa.Column("wa_message_id", sa.String(length=120), nullable=True),
        sa.Column("delivery_status", sa.String(length=30), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id", "filing_month", "reminder_day", name="uq_chase_client_month_day"),
    )


def downgrade() -> None:
    op.drop_table("chase_logs")
    op.drop_index("ix_extracted_invoices_firm_month_verified", table_name="extracted_invoices")
    op.drop_table("extracted_invoices")
    op.drop_index("ix_documents_client_month", table_name="documents")
    op.drop_table("documents")
    op.drop_index("ix_clients_firm_phone", table_name="clients")
    op.drop_table("clients")
    op.drop_index("ix_users_firm_id", table_name="users")
    op.drop_table("users")
    op.drop_table("firms")
