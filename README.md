<p align="center">
  <img src="docs/images/hero-banner.jpg" alt="DocChase AI — AI-Powered GST Invoice Automation for Indian CA Firms" width="100%" />
</p>

# DocChase AI

> **B2B AI Workflow Automation & Micro-SaaS for Indian Chartered Accountant (CA) Firms**
>
> Automatically chase clients for monthly GST invoices, extract structured invoice data with Gemini Flash Vision, validate every bill using deterministic Indian GST rules (Mod-36 GSTIN checksum & exact arithmetic checks), review flagged bills in a fast split-screen workbench, and export Tally/GSTR-ready Excel workbooks (with live formulas) and balanced Tally Prime XML.

## Live Demo

| Service | URL |
| :--- | :--- |
| **Web App (Frontend)** | https://docchase-web.onrender.com |
| **REST API** | https://docchase-api.onrender.com |
| **API Docs (Swagger)** | https://docchase-api.onrender.com/docs |
| **Health Check** | https://docchase-api.onrender.com/health |

> **Try it in 60 seconds:** Open [docchase-web.onrender.com](https://docchase-web.onrender.com) → **Register Firm** → add a client in **Clients** → open its **Magic Link** → click **`+ Clean Bill`**, **`+ ₹50 Mismatch`**, or **`+ Invalid GSTIN`** to generate demo invoices → upload → inspect flagged bills in **Review Queue** (press `Ctrl+Enter` to verify & advance) → export **Excel (`.xlsx`)** or **Tally Prime XML**.
>
> *Note: Hosted on Render's free tier — the API sleeps after 15 minutes of inactivity (~30–45s wake-up on the first request). Live demo runs in `MOCK_EXTRACTION` mode so anyone can test end-to-end without API keys.*

---

## Product Preview

<p align="center">
  <img src="docs/images/workbench-showcase.jpg" alt="DocChase AI Split-Screen Review Workbench and Client Chase Dashboard" width="100%" />
</p>

*Concept illustration of the Split-Screen Review Workbench (zoomable/rotatable invoice viewer beside editable GST fields with amber mismatch flags and `Ctrl+Enter` verification) alongside client progress tracking and one-click Excel/Tally exports.*

---

## Architecture & Data Flow

<p align="center">
  <img src="docs/images/architecture-flow.jpg" alt="DocChase AI End-to-End Architecture and Data Flow" width="100%" />
</p>

---

## Key Features

- **Deterministic Indian GST Validation Engine** (`gst_validator.py`) — Pure `Decimal` validation for official 15-character GSTIN Mod-36 checksums, valid state/UT codes, intra- vs. inter-state tax conflict detection (`IGST` vs. `CGST+SGST`), CGST/SGST equality, ₹1.00 rounding tolerance, and standardized `validation_flags`.
- **Login-Free Client Magic Upload Portal** — Multi-file drag-and-drop uploader (`/upload/:magicToken`) with magic-byte sniffing (`PDF`, `JPG`, `PNG`, `WebP`), strict `15 MB` limit, duplicate `(client_id, supplier_gstin, invoice_no)` detection, and built-in demo sample generators.
- **Split-Screen CA Review Workbench** — Zoomable, rotatable (`90°`) invoice viewer beside an editable GST form with live arithmetic mismatch highlighting and keyboard shortcuts (`Ctrl+Enter` verify & next, `Alt+→` skip).
- **One-Click Exports** — 2-sheet styled **Excel (`.xlsx`)** workbook (`GSTR_Invoices` + `Summary`) with live `=SUM(...)` totals, cross-sheet formula links, and amber highlighting on flagged rows; plus balanced **Tally Prime Purchase Voucher XML** (with automatic `Round Off` ledger balancing).
- **WhatsApp Cloud API & Async Workers** — HMAC-SHA256 verified webhook (`POST /api/webhooks/whatsapp`), `wamid` idempotency, Celery + Redis background extraction pipeline, and monthly chase reminders (Day `1`, `5`, `8`).
- **Multi-Tenant Security** — Strict `firm_id` scoping from JWTs across every query, `bcrypt` password hashing, Fernet-encrypted WhatsApp tokens, and HMAC-signed 15-minute presigned download URLs (Cloudflare R2 + local fallback).

---

## Tech Stack

- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, PostgreSQL (`psycopg` v3) / SQLite, Celery + Redis, `openpyxl`, `google-genai`, `Pillow`, `httpx`
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Lucide Icons
- **Deployment:** Docker, `docker-compose.yml`, Render Blueprint ([render.yaml](render.yaml))

---

## Local Development Quickstart

### Backend (FastAPI + SQLite + Mock Extraction)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example ..\.env
alembic upgrade head
uvicorn app.main:app --reload
```

### Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

### Run Backend Tests

```powershell
cd backend
pytest -v
```

### Run Full Stack with Docker

```powershell
copy .env.example .env
docker compose up --build
```

---

## Documentation

- Product & Engineering Spec: [docchase_ai_spec.md](docchase_ai_spec.md)
- Render Free-Tier Deployment Guide: [DEPLOYMENT_RENDER.md](DEPLOYMENT_RENDER.md)
- Agent Rules: [AGENTS.md](AGENTS.md)
- Project Skills: `.agents/skills/`
