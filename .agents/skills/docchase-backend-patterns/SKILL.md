---
name: docchase-backend-patterns
description: >-
  Backend architecture and implementation patterns for DocChase AI (FastAPI,
  SQLAlchemy 2.0, Alembic, JWT multi-tenant isolation, Fernet encryption,
  R2/local storage, Gemini Flash extraction, Celery workers, WhatsApp HMAC,
  and Excel/Tally XML exporters). Use when building or modifying backend code.
---

# DocChase AI — Backend Patterns Skill

## 1. Multi-Tenant Isolation Pattern

- Every authenticated endpoint depends on `get_current_user`.
- Always filter ORM queries by `Model.firm_id == current_user.firm_id`.
- For single-resource lookups (`GET/PATCH/DELETE /api/.../{id}`), query with both `id` and `firm_id` and return `404 Not Found` if missing (do not leak existence across firms).
- Never accept `firm_id` from client JSON payloads for creation; always set `firm_id=current_user.firm_id`.

## 2. Database Portability (PostgreSQL + SQLite)

- Use SQLAlchemy 2.0 `Mapped[...]` / `mapped_column(...)` style.
- Use `JSON` (not Postgres-only `JSONB`) or `JSON().with_variant(JSONB(), "postgresql")` so local SQLite and production Postgres share identical models and migrations.
- For UUID primary keys or string IDs: use `String(36)` storing `str(uuid.uuid4())` for seamless Postgres + SQLite compatibility.
- Store money as `Numeric(14, 2)` and manipulate in Python with `Decimal`.

## 3. Password & Secret Handling

- Hash passwords with `bcrypt` directly (avoid `passlib` compatibility issues with bcrypt 4.x/5.x on Python 3.12).
- Sign JWTs with `HS256` using `SECRET_KEY`; payload must contain `sub` (user ID), `firm_id`, `role`, and `exp`.
- Encrypt `whatsapp_access_token_enc` using `cryptography.fernet.Fernet` with `ENCRYPTION_KEY`.

## 4. Storage & File Upload Rules

- Validate uploads by inspecting **magic bytes** (`%PDF`, JPEG `\xff\xd8\xff`, PNG `\x89PNG`, WebP `RIFF....WEBP`) in addition to MIME type.
- Reject files larger than `15 * 1024 * 1024` bytes (15 MB) with HTTP `413`.
- Storage key convention: `firms/{firm_id}/clients/{client_id}/{YYYY-MM}/{uuid}.{ext}`.
- In dev (`STORAGE_BACKEND=local`), store files under `local_storage/` and serve via signed time-limited token endpoints (15-min expiry) mimicking R2 presigned URLs.

## 5. Exports

- **Excel (`openpyxl`)**: 2 sheets (`GSTR_Invoices`, `Summary`). Use dynamic `=SUM(...)` and cross-sheet formula links — never hardcoded Python sums. Dark indigo header (`#1E3A8A`), frozen `A2`, INR format `₹#,##0.00`, soft amber fill (`#FEF3C7`) on unverified flagged rows.
- **Tally XML**: Standard `<ENVELOPE>` Purchase Voucher import format with `DATE` (`YYYYMMDD`), `REFERENCE`, `PARTYLEDGERNAME`, and balanced `ALLLEDGERENTRIES.LIST`.
