# SourceIQ

SourceIQ is an AI-native strategic sourcing platform concept for corrugated packaging procurement. This repository is being built incrementally; it currently contains the product documentation and the application foundation.

## Current implementation

- React + TypeScript frontend using Vite, Tailwind CSS, and shadcn/ui-configured components.
- FastAPI backend with SQLModel, SQLite, and Pydantic settings.
- A desktop-first sourcing-event shell and an empty RFx creation flow.
- A health endpoint and event create/list endpoints so the UI can demonstrate a real frontend-to-backend connection.
- No suppliers, quotations, AI extraction, or generated analyst answers are included at this stage.

Read [the product requirements](./docs/PRD.md), [architecture](./docs/ARCHITECTURE.md), [business rules](./docs/BUSINESS_RULES.md), and [phased build plan](./docs/BUILD_PLAN.md) before extending the application.

## Requirements

- Windows 10/11 with PowerShell.
- Node.js 20.19+ or 22.12+ and npm.
- Python 3.11+ (64-bit) and the Python launcher (`py`) recommended.
- No OpenAI key is needed for this foundation phase.

## Install dependencies (PowerShell)

Run these commands from the repository root (`F:\sourceiq`):

```powershell
# Frontend
Set-Location F:\sourceiq\frontend
npm install

# Backend (return to the repository root first)
Set-Location F:\sourceiq
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Use Python 3.11 or newer. The database is created automatically at `backend\data\sourceiq.db` when the API starts.

## Start the application (two PowerShell terminals)

Terminal 1 — backend:

```powershell
Set-Location F:\sourceiq\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Terminal 2 — frontend:

```powershell
Set-Location F:\sourceiq\frontend
npm run dev
```

Open the Vite URL printed in the frontend terminal (normally `http://localhost:5173`). The Vite development server proxies `/api` requests to `http://127.0.0.1:8000`.

Alternatively, after installing dependencies, run the root helper:

```powershell
Set-Location F:\sourceiq
.\start-dev.ps1
```

It opens backend and frontend development servers in separate terminal windows. Close those windows to stop the servers.

## Verify frontend/backend communication

1. Start both servers using the instructions above.
2. The sidebar/header connection indicator should change to **API connected**.
3. Open **Sourcing events**. The page loads its event list from `GET /api/events`; initially the list is empty.
4. Choose **Create RFx**, enter a title, and create the draft. The UI sends it to `POST /api/events`.
5. Return to Sourcing events and confirm the draft appears. Refresh the browser; it should remain because it is stored in SQLite.
6. Open `http://127.0.0.1:8000/api/health` or `http://127.0.0.1:8000/docs` to inspect the backend directly.

To confirm the frontend proxy path, open browser developer tools → Network and inspect the `/api/events` and `/api/health` requests. They are same-origin requests to Vite and are forwarded to FastAPI.

## Configuration

Backend settings are read from environment variables, with optional values from the repository-root `.env` file:

The checked-in `.env.example` contains non-secret defaults. To create a local settings file only when one does not already exist:

```powershell
Set-Location F:\sourceiq
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `SourceIQ API` | FastAPI application title |
| `DATABASE_URL` | `sqlite:///./data/sourceiq.db` | SQLite URL; relative file paths resolve from the backend working directory |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | JSON array of allowed browser origins |

No secrets or AI credentials are required for the foundation. The existing `.env` file is ignored; do not commit it or put credentials in frontend variables.

## Run checks

```powershell
# Frontend production build
Set-Location F:\sourceiq\frontend
npm run build

# Backend tests
Set-Location F:\sourceiq\backend
..\.venv\Scripts\python.exe -m pytest tests -q
```

## Documentation

- [Assignment brief](./docs/ASSIGNMENT.md)
- [Product requirements](./docs/PRD.md)
- [User journeys](./docs/USER_JOURNEYS.md)
- [Architecture](./docs/ARCHITECTURE.md)
- [Data model](./docs/DATA_MODEL.md)
- [Business rules](./docs/BUSINESS_RULES.md)
- [AI workflows](./docs/AI_WORKFLOWS.md)
- [Edge cases](./docs/EDGE_CASES.md)
- [Design system](./docs/DESIGN_SYSTEM.md)
- [Test plan](./docs/TEST_PLAN.md)
- [Build plan](./docs/BUILD_PLAN.md)
