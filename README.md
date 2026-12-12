# GST Automation & Reconciliation Platform

Production-oriented, multi-client, multi-GSTIN GST reconciliation platform built for Chartered Accountants and audit teams.

> **Disclaimer:** This platform assists GST reconciliation and audit working preparation. It does **not** replace professional judgment, determine statutory ITC eligibility solely from invoice presence, file returns, or certify GST portal compliance.

---

## Architecture & Tech Stack
- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS (`frontend/`)
- **Backend:** Python FastAPI + SQLAlchemy 2.0 + Alembic + Pandas + OpenPyXL + ReportLab (`backend/`)
- **Database:** PostgreSQL (`gst_reconciliation`)
- **Authentication & Security:** JWT access/refresh tokens, bcrypt password hashing, RBAC (`admin`, `preparer`, `reviewer`), client-level workspace isolation, immutable audit logs, SHA-256 duplicate file detection, and client-scoped file storage.

---

## Local Setup Commands

### 1. Create PostgreSQL Database
```sql
CREATE DATABASE gst_reconciliation;
```

### 2. Configure Backend Environment
```powershell
cd backend
copy .env.example .env
# Edit .env with your PostgreSQL credentials and strong SECRET_KEY
```

### 3. Install Backend Dependencies & Run Migrations
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
```

### 4. Start Backend Server (with OpenAPI Docs at `/docs`)
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 5. Install & Start Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 6. Run Automated Acceptance Tests
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest -v
```

### 7. Generate Sample Test Files (Optional)
```powershell
python sample_data/generate_samples.py
```
---

## Seeded Local Development Accounts
- **Admin:** `admin@gstaudit.in` / `Admin@1234`
- **Preparer:** `preparer@gstaudit.in` / `Preparer@1234`
- **Reviewer:** `reviewer@gstaudit.in` / `Reviewer@1234`

Use **Load Demo Workspace** on the Dashboard (Admin) to populate an isolated `[DEMO]` client with sample GSTR-1, GSTR-3B, GSTR-2B, and Purchase Register data.
