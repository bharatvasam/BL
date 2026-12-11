# Client Lifecycle CRM SaaS

FastAPI + React/Vite implementation of the Phase 1 CRM scope in `Client_Lifecycle_SaaS_SOW_v2.1.docx`.

## Quick start

### Backend
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example ..\.env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs

### Frontend
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open http://localhost:5173.

## Database

Development defaults to SQLite for easy setup. Set `DATABASE_URL` to a PostgreSQL URL for production, for example:

```text
postgresql+psycopg://postgres:postgres@localhost:5432/crm
```

## Environment

Copy `.env.example` to `.env`. Never commit real secrets.
For HTTPS deployments, set `SECURE_COOKIES=true`; local HTTP development uses `false`.

## Demo data reset

To replace one active admin's company CRM records with the connected lead-to-quotation sample:

```powershell
cd backend
python -m app.seed_demo --email owner@example.com --reset
```

This keeps the company, users, login sessions, number sequences, and immutable audit history. It replaces tenant business records.

## Requirements

Open confirmations and assumptions are listed in `PENDING_REQUIREMENTS.md`.
