# ROOFVERSE AI

Initial Phase 1 foundation for the OMKARA STEEL ROOFING business platform.

## Project overview

ROOFVERSE AI is a split React and FastAPI platform. The customer and admin
applications are independent deployments that share one FastAPI backend.

Business: OMKARA STEEL ROOFING  
Owner: A. Marimuthu  
Address: 121/2A, Unnipatti Main Road, Kalligudi

## Architecture overview

- `customer-frontend`: public React customer application
- `admin-frontend`: independent React administration application
- `backend`: single privileged-access FastAPI service
- `docs`: architecture, API, and project documentation

Frontend applications use `VITE_*` variables only for public configuration.
Privileged database and API credentials must remain in backend environment
variables and must never be exposed to frontend code.

## Folder structure

```text
ROOFVERSE-AI/
├── customer-frontend/
├── admin-frontend/
├── backend/
├── docs/
├── .gitignore
└── README.md
```

## Prerequisites

- Node.js 20 or newer
- npm 10 or newer
- Python 3.11 or newer

## Installation

```powershell
cd ROOFVERSE-AI
npm install --prefix customer-frontend
npm install --prefix admin-frontend

cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run customer frontend

```powershell
cd ROOFVERSE-AI\customer-frontend
npm run dev
```

Customer URL: `http://localhost:5173`

## Run admin frontend

```powershell
cd ROOFVERSE-AI\admin-frontend
npm run dev
```

Admin URL: `http://localhost:5174`

## Run backend

```powershell
cd ROOFVERSE-AI\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

Backend URL: `http://127.0.0.1:8000`  
Health check: `http://127.0.0.1:8000/health`

## Deployment preparation

The frontends are separate Vite applications and can be deployed as separate
Vercel projects. The backend can be deployed to Render. Customer `/` and admin
`/admin` routing are configured by the applications; custom-domain production
rewrites are intentionally left for a later deployment phase.
