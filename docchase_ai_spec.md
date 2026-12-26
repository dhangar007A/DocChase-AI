# DocChase AI — Complete Product & Engineering Specification

**Target Audience:** AI Coding Agents (GitHub Copilot, OpenAI Codex, Antigravity, Cursor) and Solo Full-Stack Engineers  
**Product Category:** B2B AI Workflow Automation & Micro-SaaS for Indian Chartered Accountant (CA) Firms  
**Version:** 1.0 (MVP-to-Production Blueprint)

---

## 1. Agent Execution Directives

Read this section before generating any code. Every file, endpoint, migration, and UI view must obey these invariants:

1. **Never trust raw LLM arithmetic.** Every numeric total and tax split returned by the Vision LLM must be re-validated in deterministic Python (`gst_validator.py`). Discrepancies greater than ₹1.00 must flag the invoice for human review.
2. **Strict multi-tenant isolation.** Every database query on clients, documents, or invoices must scope by `firm_id` derived from the authenticated CA user's JWT—never trust a `firm_id` passed loosely in a request body without ownership verification.
3. **Non-blocking webhooks.** Meta WhatsApp Cloud API webhooks must verify `X-Hub-Signature-256`, persist the raw event/idempotency key (`wamid`), enqueue a background Celery task, and return `HTTP 200` within 2 seconds.
4. **Private financial storage.** Invoices contain sensitive GSTIN and financial data. Store files in private object storage (Cloudflare R2 or S3-compatible) and serve them to the frontend only via short-lived presigned URLs (15-minute expiry).
5. **Local-first developer ergonomics.** Support `MOCK_EXTRACTION=true` and SQLite fallback in `.env` so the entire backend, review queue, and Excel export can be developed and tested locally before adding live API keys.
6. **Stack lock:**
   - **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, Celery + Redis, `openpyxl`, `google-genai`, `Pillow`, `httpx`.
   - **Frontend:** React 18+, TypeScript, Vite, Tailwind CSS, TanStack Query, Lucide Icons.
   - **Database:** PostgreSQL 15+ (Supabase or Neon in production; SQLite in local dev).

---

## 2. Product Vision & Business Context

### The Core Problem
Small and mid-sized Indian Chartered Accountant (CA) firms (2–10 staff managing 50–200 SMB clients) face an intense monthly crunch before the **11th (GSTR-1)** and **20th (GSTR-3B)** of every month:
- Junior staff spend 40–60% of their week manually messaging clients on WhatsApp to chase missing purchase and sales invoices.
- Clients send skewed mobile camera photos, multi-page PDFs, and duplicate bills across disorganized WhatsApp chats.
- Staff manually download files, type supplier GSTINs, invoice numbers, dates, HSN/SAC codes, taxable values, and CGST/SGST/IGST splits into Excel or Tally, causing clerical errors and GSTR-2B mismatches.

### The Core Product Promise
Clients forward invoice photos or PDFs to the CA firm's dedicated WhatsApp number—or bulk-upload them via a login-free magic link. **DocChase AI** automatically chases non-responsive clients, extracts structured invoice JSON via a Vision LLM, runs deterministic Indian GST validation rules, routes only flagged or unverified bills to a fast split-screen CA review queue, and exports a clean Tally/GSTR-ready Excel workbook (and optional Tally XML) in one click.

### Commercial & Pricing Context
- **Entry Offer (Productized Service):** ₹25,000 one-time onboarding/setup + ₹6,000/month retainer per CA firm.
- **Self-Serve SaaS Tier:** ₹4,999/month (up to 1,500 invoices/month across 100 clients); ₹9,999/month (up to 5,000 invoices/month).

### Strict MVP Scope Boundaries

| Area | Build in Version 1.0 (Must-Have) | Defer to Version 2.0 (Do Not Build Now) |
| :--- | :--- | :--- |
| **Client Chasing** | Scheduled WhatsApp reminders on 1st, 5th, and 8th of the month for clients with 0 uploads. | AI conversational chatbot replying to arbitrary tax advice questions. |
| **Document Intake** | WhatsApp Cloud API image/PDF intake + login-free client web magic link. | Direct Gmail/Outlook inbox scraping or mobile native app. |
| **AI Extraction** | Single-pass Gemini Flash Vision structured JSON extraction for header + tax totals. | Line-item inventory SKU matching or self-hosted OCR training. |
| **Validation** | Official 15-char GSTIN Mod-36 checksum, state code check, tax math check, duplicate check. | Live GSTN/GSP portal API filing or automated GSTR-2B reconciliation. |
| **CA Review UI** | Split-screen image/PDF viewer beside editable GST fields with keyboard shortcuts. | Full CA practice management ERP (billing, timesheets, payroll). |
| **Export** | Formatted `.xlsx` workbook (with `SUM` formulas) + Tally Prime Purchase Voucher XML. | Direct live Tally ODBC/TCP connector plugin. |

---

## 3. System Architecture & End-to-End Data Flow

### Architecture Layers
1. **Ingestion Layer:** Meta WhatsApp Cloud API webhook (`POST /api/webhooks/whatsapp`) and login-free Client Magic Upload Portal (`POST /api/intake/{magic_token}`).
2. **API & Auth Layer (FastAPI):** Handles CA firm authentication (JWT), client/firm CRUD, presigned R2 URLs, review queue queries, verification updates, and workbook streaming.
3. **Async Worker Layer (Celery + Redis):**
   - `process_invoice_document`: Downloads media (from Meta Graph API or R2), resizes mobile photos to max 1600px width, converts PDF pages to images if needed, invokes Gemini Flash Vision, runs `gst_validator`, and writes `extracted_invoices`.
   - `run_monthly_chase`: Daily Beat task that identifies clients who have not uploaded invoices for the active filing cycle and dispatches Meta-approved WhatsApp utility templates.
4. **Storage Layer:** PostgreSQL for relational ledgers and audit trails; Cloudflare R2 for encrypted raw invoice files.
5. **Presentation Layer (React + TypeScript):** CA Firm Dashboard, Client Chase Tracker, and Split-Screen Verification Workbench.

### Invoice Processing Lifecycle
1. Client sends a bill photo on WhatsApp (or drops 15 PDFs into their magic link).
2. API validates file type (`pdf`, `jpg`, `jpeg`, `png`, `webp`) and size (`<= 15 MB`), uploads raw bytes to R2 at `firms/{firm_id}/clients/{client_id}/{YYYY-MM}/{uuid}.{ext}`, creates a `documents` row (`status = QUEUED`), and enqueues `process_invoice_document(document_id)`.
3. Celery worker preprocesses the image (`<= 1600px` width, JPEG quality 85) and calls Gemini Flash with `response_mime_type="application/json"` and `response_schema=InvoiceExtractionResult`.
4. Worker runs deterministic Python validation (`validate_invoice_fields`) and checks for composite uniqueness on `(client_id, supplier_gstin, invoice_no)`.
5. If `validation_flags` is non-empty or `confidence_score < 0.85`, `documents.status` becomes `FLAGGED`; otherwise `EXTRACTED`.
6. CA staff open the Split-Screen Review Queue, visually confirm or fix amber-highlighted fields, and press `Ctrl+Enter` (`PATCH /api/invoices/{id}/verify`).
7. Before the filing deadline, the CA clicks **Export Excel** (`GET /api/clients/{id}/export?month=YYYY-MM`) to download the formatted `.xlsx` workbook.

---

## 4. Target Monorepo Directory Structure

```text
docchase-ai/
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI app factory, CORS, lifespan, routers
│   │   ├── config.py                   # Pydantic BaseSettings (.env loader)
│   │   ├── database.py                 # SQLAlchemy engine, SessionLocal, get_db
│   │   ├── models.py                   # ORM models (Firm, User, Client, Document, ExtractedInvoice, ChaseLog)
│   │   ├── schemas.py                  # Pydantic v2 request/response & LLM extraction schemas
│   │   ├── security.py                 # Password hashing (argon2/bcrypt), JWT, Meta HMAC check
│   │   ├── routes/
│   │   │   ├── auth.py                 # Register firm, login, current user
│   │   │   ├── clients.py              # Client CRUD, CSV bulk import, magic-link generator
│   │   │   ├── intake.py               # Magic-link upload + WhatsApp GET/POST webhooks
│   │   │   ├── review.py               # Review queue, verify PATCH, presigned file URL
│   │   │   └── export.py               # Excel (.xlsx) & Tally XML export endpoints
│   │   ├── services/
│   │   │   ├── storage.py              # Cloudflare R2 (boto3) + local filesystem fallback
│   │   │   ├── vision_extractor.py     # Pillow resize + Gemini Flash structured JSON + mock mode
│   │   │   ├── gst_validator.py        # Official Indian GSTIN Mod-36 checksum & math engine
│   │   │   ├── whatsapp_client.py      # Meta Graph API media download & template sender
│   │   │   ├── excel_exporter.py       # Styled openpyxl workbook with SUM formulas
│   │   │   └── tally_xml_exporter.py   # Tally Prime Purchase Voucher XML builder
│   │   └── workers/
│   │       ├── celery_app.py           # Celery + Redis configuration & Beat schedule
│   │       └── tasks.py                # process_invoice_document & run_monthly_chase
│   ├── alembic/                        # Database migrations
│   ├── tests/
│   │   ├── test_gst_validator.py
│   │   ├── test_pipeline.py
│   │   └── test_exporters.py
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/client.ts               # Axios/fetch wrapper with JWT interceptor
│   │   ├── pages/
│   │   │   ├── LoginPage.tsx
│   │   │   ├── DashboardPage.tsx       # Filing progress matrix & KPI cards
│   │   │   ├── ClientsPage.tsx         # Client list, CSV import, copy magic link, chase trigger
│   │   │   ├── ReviewWorkbenchPage.tsx # Split-screen image/PDF viewer + editable GST form
│   │   │   └── MagicUploadPage.tsx     # Public client drag-and-drop upload page
│   │   ├── components/
│   │   │   ├── InvoiceViewer.tsx       # Zoom, rotate, pan controls for images & PDFs
│   │   │   ├── ValidationBadge.tsx     # Amber/green flag pills
│   │   │   └── ExportModal.tsx         # Month picker & Excel/XML download
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml                  # Postgres, Redis, FastAPI, Celery worker, Beat, Frontend
├── .env.example
└── README.md
```

---

## 5. Database Schema Specification

All tables use `created_at` (`TIMESTAMPTZ`, UTC default). Add composite indexes where specified.

| Table | Columns & Types | Constraints & Indexes |
| :--- | :--- | :--- |
| `firms` | `id (PK)`, `firm_name (VARCHAR 200)`, `ca_email (VARCHAR 200)`, `whatsapp_phone_id (VARCHAR 80)`, `whatsapp_access_token_enc (TEXT)`, `plan_tier (VARCHAR 30)`, `created_at` | `UNIQUE(ca_email)` |
| `users` | `id (PK)`, `firm_id (FK firms.id)`, `full_name (VARCHAR 150)`, `email (VARCHAR 200)`, `password_hash (TEXT)`, `role (VARCHAR 20: admin/staff)`, `is_active (BOOL)`, `created_at` | `UNIQUE(email)`, `INDEX(firm_id)` |
| `clients` | `id (PK)`, `firm_id (FK firms.id)`, `business_name (VARCHAR 200)`, `gstin (VARCHAR 15)`, `contact_name (VARCHAR 150)`, `contact_phone (VARCHAR 20)`, `filing_cycle (VARCHAR 20: monthly/quarterly)`, `magic_token (VARCHAR 64)`, `chase_enabled (BOOL)`, `created_at` | `UNIQUE(magic_token)`, `INDEX(firm_id, contact_phone)` |
| `documents` | `id (PK)`, `firm_id (FK)`, `client_id (FK clients.id)`, `filing_month (VARCHAR 7: YYYY-MM)`, `storage_key (VARCHAR 500)`, `original_filename (VARCHAR 255)`, `mime_type (VARCHAR 100)`, `source (VARCHAR 20: whatsapp/web)`, `wa_message_id (VARCHAR 120)`, `status (VARCHAR 20: QUEUED/PROCESSING/EXTRACTED/FLAGGED/VERIFIED/FAILED)`, `confidence_score (FLOAT)`, `error_message (TEXT)`, `uploaded_at` | `UNIQUE(wa_message_id)` (nullable), `INDEX(client_id, filing_month)` |
| `extracted_invoices` | `id (PK)`, `document_id (FK documents.id)`, `firm_id (FK)`, `client_id (FK clients.id)`, `filing_month (VARCHAR 7)`, `supplier_name (VARCHAR 250)`, `supplier_gstin (VARCHAR 15)`, `invoice_no (VARCHAR 100)`, `invoice_date (VARCHAR 20)`, `hsn_sac (VARCHAR 20)`, `taxable_value (NUMERIC 14,2)`, `cgst (NUMERIC 14,2)`, `sgst (NUMERIC 14,2)`, `igst (NUMERIC 14,2)`, `grand_total (NUMERIC 14,2)`, `validation_flags (JSONB)`, `is_verified (BOOL)`, `verified_by (FK users.id)`, `verified_at` | `UNIQUE(document_id)`, `UNIQUE(client_id, supplier_gstin, invoice_no)`, `INDEX(firm_id, filing_month, is_verified)` |
| `chase_logs` | `id (PK)`, `client_id (FK clients.id)`, `filing_month (VARCHAR 7)`, `reminder_day (INT: 1/5/8)`, `wa_message_id (VARCHAR 120)`, `delivery_status (VARCHAR 30)`, `sent_at` | `UNIQUE(client_id, filing_month, reminder_day)` |

---

## 6. Deterministic Indian GST Validation Engine

Implement `app/services/gst_validator.py` as a pure, side-effect-free module with 100% unit test coverage.

### Official 15-Character GSTIN Checksum (Mod-36)
1. Strip whitespace and uppercase input.
2. Match regex: `^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`.
3. Verify first 2 digits (`state_code`) are in `{"01".."38", "97"}`.
4. Compute the 15th check digit over characters `0..13` using alphabet `0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ`:
   - `code_point = ALPHABET.index(char)`
   - `factor = 1` if index is even, `2` if index is odd
   - `product = code_point * factor`
   - `digit = (product // 36) + (product % 36)`
   - `total = sum(digit for all 14 chars)`
   - `expected_char = ALPHABET[(36 - (total % 36)) % 36]`
5. Reject if `gstin[14] != expected_char`.

### Standardized `validation_flags` Rules
Every extracted or edited invoice runs through `validate_invoice_fields(...)` and collects zero or more flags:

| Flag Code | Trigger Condition |
| :--- | :--- |
| `MISSING_INVOICE_NO` | `invoice_no` is empty or null. |
| `MISSING_GSTIN` | `supplier_gstin` is empty or null. |
| `INVALID_GSTIN_CHECKSUM` | Fails regex, invalid state code, or Mod-36 check digit mismatch. |
| `CONFLICT_IGST_AND_CGST_SGST` | `igst > 0` AND (`cgst > 0` OR `sgst > 0`). Indian GST invoices are either intra-state or inter-state, never both. |
| `UNEQUAL_CGST_SGST` | `abs(cgst - sgst) > 0.50` when either is nonzero. |
| `TOTAL_MISMATCH_INR_<diff>` | `abs((taxable_value + cgst + sgst + igst) - grand_total) > 1.00`. |
| `NON_POSITIVE_TOTAL` | `grand_total <= 0`. |
| `LOW_CONFIDENCE` | `confidence_score < 0.85`. |
| `DUPLICATE_INVOICE` | `(client_id, supplier_gstin, invoice_no)` already exists in DB. |

---

## 7. Vision LLM Extraction Contract

### Image Preprocessing
- **JPEG/PNG/WebP:** Convert to RGB with Pillow. If `width > 1600`, resize proportionally (`LANCZOS`) to `width = 1600` and save as JPEG quality 85. This reduces Vision token spend by ~60% while keeping small invoice numbers legible.
- **PDF:** Pass native PDF bytes directly to Gemini Flash (supported natively by `google-genai`), or render pages at 200 DPI if splitting multi-invoice PDFs.

### Structured Output Schema (`InvoiceExtractionResult`)
```json
{
  "supplier_name": "Apex Industrial Supplies Pvt Ltd",
  "supplier_gstin": "27AABCU9603R1ZN",
  "invoice_no": "INV/2026-27/0412",
  "invoice_date": "2026-12-14",
  "hsn_sac": "8471",
  "taxable_value": 10000.00,
  "cgst": 900.00,
  "sgst": 900.00,
  "igst": 0.00,
  "grand_total": 11800.00,
  "confidence_score": 0.96
}
```

### Prompt & Model Settings
- **Model:** `gemini-2.5-flash` (configurable via `GEMINI_MODEL`).
- **Temperature:** `0.0` (strictly deterministic).
- **Prompt:** Instruct the model to act as an Indian GST accounting clerk, normalize dates to `YYYY-MM-DD`, strip spaces from GSTINs, return `0.0` for absent tax components, and never guess illegible digits (lower `confidence_score` instead).
- **Retries:** Exponential backoff (3 attempts: 2s, 6s, 15s) on HTTP `429` or `5xx`; on permanent failure, mark `documents.status = FAILED` with `error_message`.

---

## 8. Complete REST API & Webhook Specification

### Auth & Onboarding
- `POST /api/auth/register` — Creates `Firm` + admin `User`, returns JWT access token.
- `POST /api/auth/login` — Verifies credentials, returns JWT (`sub`, `firm_id`, `role`).
- `GET /api/clients` / `POST /api/clients` — Lists or adds SMB clients; auto-generates cryptographically random `magic_token`.
- `POST /api/clients/import-csv` — Bulk imports clients (`business_name,gstin,contact_name,contact_phone,filing_cycle`).

### Intake & WhatsApp Webhooks
- `POST /api/intake/magic/{magic_token}` — Public multipart upload (`filing_month`, `files[]`). Accepts up to 20 files per batch, stores in R2, enqueues Celery extraction, returns list of `document_id`s.
- `GET /api/webhooks/whatsapp` — Verifies Meta `hub.mode=subscribe` and `hub.verify_token`, returns `hub.challenge`.
- `POST /api/webhooks/whatsapp` — Verifies `X-Hub-Signature-256` against `META_APP_SECRET`, maps sender phone number to `clients.contact_phone`, ignores duplicate `wamid`, downloads media via Meta Graph API inside Celery worker, and replies on WhatsApp with `"Received! Processing invoice for {filing_month}."`.

### Review Queue & Verification
- `GET /api/review-queue?month=YYYY-MM&client_id=&status=FLAGGED|EXTRACTED|VERIFIED` — Returns paginated invoices for the authenticated firm along with 15-minute presigned R2 URLs for the original document.
- `PATCH /api/invoices/{invoice_id}/verify` — Accepts edited invoice fields, re-runs `validate_invoice_fields`, sets `is_verified = true`, `verified_by`, `verified_at`, and updates `documents.status = VERIFIED`.
- `DELETE /api/invoices/{invoice_id}` — Deletes accidental or non-invoice uploads (e.g., client sent a selfie or blank photo).

### Monthly Chasing & Exports
- `POST /api/chase/trigger` — Manually triggers WhatsApp reminder template for selected pending clients (respects `chase_logs` idempotency).
- `GET /api/clients/{client_id}/export?month=YYYY-MM&format=xlsx` — Streams `DocChase_{Client}_{YYYY-MM}.xlsx`.
- `GET /api/clients/{client_id}/export?month=YYYY-MM&format=tally_xml` — Streams Tally Prime compatible Purchase Voucher XML.

---

## 9. Frontend Specification (React + TypeScript + Tailwind)

### 1. Firm Dashboard (`DashboardPage.tsx`)
- **Month Selector:** Defaults to previous calendar month (the active GST filing period).
- **KPI Strip:** Total Clients, Clients Uploaded (%), Invoices Pending Review, Verified Invoices.
- **Client Filing Matrix Table:** Columns for Client Name, GSTIN, Uploaded Count, Flagged Count, Verified Count, Last Chase Sent, and quick actions (`Review`, `Copy Magic Link`, `Export Excel`).

### 2. Split-Screen Review Workbench (`ReviewWorkbenchPage.tsx`)
- **Left Pane (55% width):** Original invoice image or PDF rendered via presigned URL, with toolbar buttons for `Zoom In`, `Zoom Out`, `Rotate 90°`, and `Reset`.
- **Right Pane (45% width):** Editable GST form showing `ValidationBadge` pills at the top.
  - Live client-side math indicator showing `Taxable + CGST + SGST + IGST` vs. `Grand Total` as the CA edits.
  - Keyboard shortcuts: `Ctrl + Enter` (or `Cmd + Enter`) saves, marks verified, and auto-loads the next unverified invoice; `Alt + Right` skips to next.

### 3. Login-Free Client Magic Upload (`MagicUploadPage.tsx`)
- Accessible at `/upload/{magic_token}` with zero login required.
- Displays CA Firm name, Client business name, and Filing Month dropdown.
- Drag-and-drop multi-file uploader showing per-file upload progress and status (`Received`, `Duplicate Skipped`, `Unsupported File`).

---

## 10. Excel & Tally Export Specification

### Excel Workbook (`excel_exporter.py`)
Produce a 2-sheet `.xlsx` workbook via `openpyxl`:
1. **`GSTR_Invoices` Sheet:**
   - Columns: `Invoice Date`, `Invoice No`, `Supplier Name`, `Supplier GSTIN`, `HSN/SAC`, `Taxable Value`, `CGST`, `SGST`, `IGST`, `Grand Total`, `Status`, `Validation Flags`.
   - Styling: Dark indigo header (`#1E3A8A`, white bold text), frozen header row (`A2`), INR currency format (`₹#,##0.00`) right-aligned on columns F–J, soft amber fill (`#FEF3C7`) on unverified flagged rows.
   - Totals Row: Dynamic Excel formulas (`=SUM(F2:F{n})` through `=SUM(J2:J{n})`)—never hardcoded Python sums.
2. **`Summary` Sheet:**
   - Client metadata (Name, GSTIN, Filing Month), counts (Total, Verified, Flagged), and cross-sheet formula links (`=GSTR_Invoices!F{total_row}` etc.).

### Tally Prime XML (`tally_xml_exporter.py`)
Generate standard `<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY>...` containing one `<VOUCHER VCHTYPE="Purchase" ACTION="Create">` per verified invoice with `DATE` (`YYYYMMDD`), `REFERENCE` (`invoice_no`), `PARTYLEDGERNAME` (`supplier_name`), and balanced `ALLLEDGERENTRIES.LIST` entries for Purchase, Input CGST, Input SGST, and Input IGST.

---

## 11. Security, Privacy & Reliability Checklist

- **Encryption at Rest:** Encrypt `whatsapp_access_token_enc` using Fernet (`cryptography`) with an env-provided `ENCRYPTION_KEY`.
- **Webhook Security:** Reject any `POST /api/webhooks/whatsapp` whose `X-Hub-Signature-256` fails `hmac.compare_digest`.
- **Upload Validation:** Verify magic bytes (not just filename extension) and enforce a strict `15 MB` upload limit per file.
- **Rate Limiting:** Rate-limit public `/api/intake/magic/{token}` to 30 requests/minute per IP to prevent abuse.
- **Observability:** Log structured JSON with `document_id`, `firm_id`, `latency_ms`, `llm_tokens_used`, and `validation_flags` so extraction accuracy and unit costs can be monitored per CA firm.

---

## 12. Phased Implementation Plan (Prompts for Coding Agents)

Execute these milestones sequentially. Do not proceed to the next milestone until all acceptance criteria pass.

### Milestone 1: Backend Core, DB Schema & GST Validator
- **Scope:** Set up FastAPI, SQLAlchemy 2.0 models, Alembic initial migration, JWT auth, Firm/Client CRUD, and `gst_validator.py`.
- **Acceptance Criteria:** `pytest tests/test_gst_validator.py` passes 100% (valid GSTINs, invalid checksums, state code checks, CGST/IGST conflict, total mismatch). Auth endpoints return valid JWTs and enforce `firm_id` isolation.

### Milestone 2: Vision Extraction, Storage & Upload Pipeline
- **Scope:** Implement `storage.py` (R2 + local fallback), `vision_extractor.py` (Pillow resize + Gemini Flash + `MOCK_EXTRACTION` mode), duplicate detection (`409 Conflict`), and `POST /api/intake/magic/{token}`.
- **Acceptance Criteria:** Uploading a sample invoice image or PDF creates `documents` and `extracted_invoices` rows, flags mismatches accurately, and blocks duplicate `(client_id, supplier_gstin, invoice_no)` uploads.

### Milestone 3: Review Queue API & Excel/Tally Exporters
- **Scope:** Implement `GET /api/review-queue`, `PATCH /api/invoices/{id}/verify`, `excel_exporter.py`, and `tally_xml_exporter.py`.
- **Acceptance Criteria:** Exported `.xlsx` opens cleanly in `openpyxl`/Excel with working `=SUM(...)` and cross-sheet formulas, amber highlighting on flagged rows, and zero formula errors.

### Milestone 4: Async Celery Workers & WhatsApp Cloud API Integration
- **Scope:** Configure Redis + Celery worker + Celery Beat, implement `GET/POST /api/webhooks/whatsapp` with HMAC verification, media download, and scheduled monthly chase reminders (`1st`, `5th`, `8th`).
- **Acceptance Criteria:** Simulated Meta webhook payload returns `200 OK` in under 500ms, ignores duplicate `wamid`, and processes media asynchronously in Celery.

### Milestone 5: React Frontend (Dashboard, Magic Upload & Split-Screen Workbench)
- **Scope:** Scaffold Vite + React + TypeScript + Tailwind app with Login, Dashboard matrix, Client manager, public Magic Upload page, and Split-Screen Review Workbench with zoom/rotate and `Ctrl+Enter` verification.
- **Acceptance Criteria:** End-to-end flow works in browser: create client -> upload invoice via magic link -> review side-by-side -> edit & verify -> download Excel workbook.

### Milestone 6: Dockerization & Production Deployment
- **Scope:** Write `Dockerfile`s, `docker-compose.yml`, health checks (`/health`), and production deployment guide (Render/Railway for FastAPI + Celery, Vercel for React, Supabase for Postgres, Upstash for Redis, Cloudflare R2 for storage).
- **Acceptance Criteria:** `docker compose up --build` starts the full stack cleanly and passes the end-to-end integration test suite.
