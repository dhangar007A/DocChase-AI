# DocChase AI — Agent Engineering Rules

Always follow these invariants when building, modifying, or reviewing any file in **DocChase AI** (see full spec in `docchase_ai_spec.md`).

## Non-Negotiable Invariants

1. **Never trust raw LLM arithmetic.** Every numeric total and tax split returned by the Vision LLM must be re-validated in deterministic Python (`backend/app/services/gst_validator.py`). Discrepancies greater than ₹1.00 must flag the invoice (`TOTAL_MISMATCH_INR_<diff>`).
2. **Strict multi-tenant isolation.** Every DB query on `clients`, `documents`, `extracted_invoices`, or `chase_logs` must scope by `firm_id` derived from the authenticated user's JWT (`current_user.firm_id`). Never trust a `firm_id` supplied in a request body or query param without verifying ownership.
3. **Non-blocking webhooks.** `POST /api/webhooks/whatsapp` must verify `X-Hub-Signature-256` using `hmac.compare_digest`, persist the idempotency key (`wamid`), enqueue a background Celery task, and return `HTTP 200` within 2 seconds.
4. **Private financial storage.** Raw invoices contain sensitive GSTIN and financial data. Store files in private Cloudflare R2 (or local fallback in dev) and serve to the frontend only via short-lived presigned URLs (15-minute expiry).
5. **Local-first developer ergonomics.** Keep `MOCK_EXTRACTION=true`, `STORAGE_BACKEND=local`, and SQLite fallback working so the entire backend, review queue, and exports can be developed and tested locally without live API keys.
6. **Stack lock:**
   - **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, Celery + Redis, `openpyxl`, `google-genai`, `Pillow`, `httpx`.
   - **Frontend:** React 18+, TypeScript, Vite, Tailwind CSS, TanStack Query, Lucide Icons.
   - **Database:** PostgreSQL 15+ in production; SQLite in local dev.

## Security & Code Conventions

- Encrypt `firms.whatsapp_access_token_enc` using Fernet (`cryptography`) with `ENCRYPTION_KEY`.
- Validate uploaded files by magic bytes (not just filename extension) and enforce a strict `15 MB` limit per file.
- Use `Decimal` (2 decimal places) or rounded numeric math for all monetary calculations — never raw floating-point comparisons without tolerance.
- All timestamps are UTC (`timezone.utc`).
- All API routes live under `/api/...`, except `/health`.
- After backend changes, run `pytest` from `backend/`.

## Workspace Skills (Load on Demand)

- `.agents/skills/docchase-gst-engine/SKILL.md` — Indian GSTIN Mod-36 checksum, state codes, tax math rules, and `validation_flags`.
- `.agents/skills/docchase-backend-patterns/SKILL.md` — FastAPI multi-tenancy, SQLAlchemy 2.0, Alembic, storage, Celery, WhatsApp HMAC, and exporters.
- `.agents/skills/docchase-frontend-patterns/SKILL.md` — React/TS/Tailwind architecture, Review Workbench shortcuts, and Magic Upload Portal UX.

## Milestone Sequence

1. **M1 (Done/Active):** Backend core, DB schema, Alembic migration, JWT auth, Firm/Client CRUD, `gst_validator.py`, and unit tests.
2. **M2:** Storage service (R2 + local), `vision_extractor.py` (Pillow + Gemini Flash + mock), duplicate detection, `POST /api/intake/magic/{token}`.
3. **M3:** Review queue API, verify/delete endpoints, `excel_exporter.py` (live formulas), `tally_xml_exporter.py`.
4. **M4:** Celery + Redis workers, WhatsApp Cloud API webhook (HMAC + idempotency + media download), monthly chase scheduler (1st, 5th, 8th).
5. **M5:** React frontend (Login, Dashboard matrix, Clients manager, Magic Upload, Split-Screen Review Workbench).
6. **M6:** Dockerfiles, `docker-compose.yml`, `/health`, and deployment guide.
