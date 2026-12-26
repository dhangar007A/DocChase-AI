# DocChase AI

B2B AI Workflow Automation & Micro-SaaS for Indian Chartered Accountant (CA) firms.
Clients forward invoice photos/PDFs via WhatsApp or a login-free magic link. DocChase AI extracts structured invoice JSON via Gemini Flash Vision, validates every field deterministically with Indian GSTIN Mod-36 checksum and tax-math checks, routes flagged bills to a split-screen CA review queue, and exports Tally/GSTR-ready Excel workbooks (with live formulas) and Tally Prime XML.

## Quickstart (Local Development)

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

### Run Tests

```powershell
cd backend
pytest -v
```

API docs available at `http://localhost:8000/docs`.

## Documentation

- Product & Engineering Spec: [docchase_ai_spec.md](docchase_ai_spec.md)
- Agent Rules: [AGENTS.md](AGENTS.md)
- Project Skills: `.agents/skills/`
