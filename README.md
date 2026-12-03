# SourceIQ

SourceIQ is an AI-native strategic sourcing platform prototype for corrugated packaging procurement. It contains the application foundation, conversational RFx drafting and publication, simulated supplier response intake, and Phase 7 multi-format AI document extraction and review.

## Current implementation

- React + TypeScript frontend using Vite, Tailwind CSS, and shadcn/ui-configured components.
- FastAPI backend with SQLModel, SQLite, and Pydantic settings.
- A desktop-first sourcing-event shell and split-screen conversational RFx co-pilot with editable scope, line item, questionnaire, and terms tabs.
- A health endpoint and event create/list endpoints so the UI can demonstrate a real frontend-to-backend connection.
- OpenAI Responses API integration using structured output and schema-validated draft-update function calls; conversations and draft state persist in SQLite.
- Buyer spreadsheet attachments (XLSX or UTF-8 CSV), source/assumption provenance, missing-field publication blocking, explicit buyer confirmation, and versioned published snapshots.
- Buyer-side database records for one synthetic annual corrugated RFx, 30 line requirements, five fictional supplier profiles, 15 questionnaire definitions, and historical spend records.
- Five original synthetic supplier response sets, questionnaire documents and supporting documents.
- Real OpenAI extraction for XLSX, PDF, DOCX, JPEG/PNG, captured email bodies and bounded text. Candidate outputs, evidence, issues and run history persist when a source is processed; they are not seeded as answers.
- Phase 8A–8D mapping, normalization, buyer corrections and qualification review plus a Phase 9 comparative statement are in the working tree, with end-to-end release acceptance outstanding. Normalization is gated per field by buyer mapping and evidence; unresolved FX/unit basis remains blocked. Exact checked per-unit line freight is shown separately in the pre-tax landed rate; taxes and fixed/location freight remain excluded. Phase 9 uses persisted, fingerprinted comparison snapshots and snapshot-consistent CSV export. See `docs/PHASE_8_TO_15_EXECUTION_TRACKER.md` for current phase status and verified checks.

Read [the product requirements](./docs/PRD.md), [architecture](./docs/ARCHITECTURE.md), [business rules](./docs/BUSINESS_RULES.md), and [phased build plan](./docs/BUILD_PLAN.md) before extending the application.

Phase 5 received Product Manager UAT acceptance. Phase 6 adds versioned RFx publication, simulated supplier invitations and original response intake. Phase 7 adds source-backed multi-format AI extraction. **Phase 7 remains NO-GO:** a bounded live API check returned `credit_balance_exhausted`, image extraction/evidence findings remain review-required, and the active supplier inbox has no responses for full workflow UAT. Basic frontend/backend connectivity is verified. Phase 8A is now in progress under explicit user direction; its mapping API requires the backend service to reload before the running UI can use the new route. See the [Phase 7 exit report](./docs/PHASE_7_EXIT_REPORT.md), [Phase 8A report](./docs/PHASE_8A_IMPLEMENTATION_REPORT.md), [Phase 8–15 tracker](./docs/PHASE_8_TO_15_EXECUTION_TRACKER.md), [evaluation report](./docs/qa/phase-7/AI_EXTRACTION_EVALUATION_REPORT.md), and [Phase 8–15 plan](./docs/PHASE_8_TO_15_MASTER_EXECUTION_PLAN.md).

## Requirements

- Windows 10/11 with PowerShell.
- Node.js 20.19+ or 22.12+ and npm.
- Python 3.11+ (64-bit).
- An OpenAI API key and a model available to the account are needed for live RFx drafting and supplier document extraction.
- API credentials are server-side only; do not put them in frontend variables.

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

## Generate the synthetic dataset

From a PowerShell terminal:

```powershell
Set-Location F:\sourceiq\backend
$env:DATABASE_URL = "sqlite:///./data/sourceiq.db"
..\.venv\Scripts\python.exe -m scripts.generate_demo_data
```

The command writes source documents under `backend\fixtures\source_documents`, independent test-only ground truth under `backend\tests\fixtures\ground_truth`, and idempotently seeds only buyer requirements, supplier master profiles, questionnaire definitions, and historical spend into SQLite. The expected extraction values and test-only award scenario oracle are not inserted into the database and must never be read by runtime AI extraction.

## Reset the demo database

The reset script recreates the configured database in its pre-response state. It requires an explicit confirmation flag and does not delete source documents:

```powershell
Set-Location F:\sourceiq\backend
$env:DATABASE_URL = "sqlite:///./data/sourceiq.db"
..\.venv\Scripts\python.exe -m scripts.reset_demo --confirm
```

This removes all database records, including any responses, corrections, or analysis runs, and reseeds the synthetic buyer-side reference data. Do not use it against a database containing data you need.

## Start the application (two PowerShell terminals)

Terminal 1 — backend:

```powershell
Set-Location F:\sourceiq\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Terminal 2 — frontend:

```powershell
Set-Location F:\sourceiq\frontend
npm run dev -- --port 5174 --strictPort
```

Open `http://127.0.0.1:5174`. The Vite development server proxies `/api` to `http://127.0.0.1:8000`. If port 5174 is already in use, check the existing listener before starting a second frontend.

Alternatively, after installing dependencies, run the root helper:

```powershell
Set-Location F:\sourceiq
.\start-dev.ps1
```

It opens backend and frontend development servers in separate terminal windows. Close those windows to stop the servers.

## Verify frontend/backend communication

1. Start both servers using the instructions above.
2. The sidebar/header connection indicator should change to **API connected**.
3. Open **Sourcing events**. The page loads the seeded annual RFx from `GET /api/events`.
4. Choose **Create RFx** and describe a buyer requirement to the co-pilot. Its conversation and RFx changes are saved in SQLite.
5. Confirm the new line item appears in the right-hand draft; refresh the page to verify the conversation and draft are restored.
6. Open `http://127.0.0.1:8000/api/health` or `http://127.0.0.1:8000/docs` to inspect the backend directly.

To confirm the frontend proxy path, open browser developer tools → Network and inspect the `/api/events` and `/api/health` requests. They are same-origin requests to Vite and are forwarded to FastAPI.

## Configuration

Backend settings are read from environment variables, with optional values from the repository-root `.env` file:

The checked-in `.env.example` contains placeholders and non-secret defaults. Set `OPENAI_API_KEY` and `OPENAI_MODEL` in the repository-root `.env` file before using AI. Never commit `.env` or put the key in frontend variables. To create the local file only when one does not already exist:

```powershell
Set-Location F:\sourceiq
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `SourceIQ API` | FastAPI application title |
| `DATABASE_URL` | `sqlite:///./data/sourceiq.db` | SQLite URL; relative file paths resolve from the backend working directory |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | JSON array of allowed browser origins |
| `OPENAI_API_KEY` | — | Secret API key for server-side OpenAI Responses API calls |
| `OPENAI_MODEL` | — | Model identifier accessible to the configured account |
| `RFX_BUSINESS_TIMEZONE` | `Asia/Kolkata` | Timezone used to interpret local RFx timestamps and display deadlines |
| `RFX_DATE_ONLY_DEADLINE_HOUR` | `17` | Proposed local hour for date-only deadlines; remains an unconfirmed assumption |

Delivery dates are calendar dates. Response deadlines are stored as UTC instants and shown in the configured business timezone. If a buyer supplies only a deadline date, SourceIQ proposes 17:00 local time, marks that time as unconfirmed, and blocks publication until the buyer confirms it. Timestamps without an offset are interpreted in the configured business timezone; timestamps with offsets preserve their specified instant.

The existing `.env` file is ignored by Git.

## Test OpenAI API connectivity

The script sends one short real Responses API request using the model and key in `.env`. It reports the model and response but never prints the key:

```powershell
Set-Location F:\sourceiq\backend
..\.venv\Scripts\python.exe -m scripts.test_openai_connection
```

## Create an RFx with the co-pilot

1. Run the frontend and backend, then open `/events/new` on the Vite URL shown in your terminal. Use 5174 for the existing working frontend.
2. Describe the sourcing need in natural language. The co-pilot uses the configured model; it is not a scripted demo.
3. Check that requirements appear in the right-hand draft. The conversation, updates, and questionnaire are persisted.
4. Attach the [30-item synthetic buyer workbook](backend/fixtures/buyer_requirements/SYN-BUYER-30_requirements.xlsx) and wait for **Uploaded**. Enter “Import all items as buyer requirements” and press **Send**. Review the reconciliation report and source row links before publishing.
5. Review the proposed-assumption panel. AI suggestions remain unconfirmed until explicitly approved; direct edits are recorded as buyer-provided.
6. Fill the fields listed in the readiness panel. Publishing is blocked while required fields or unapproved assumptions remain.
7. Choose **Review & publish** and confirm the browser prompt to create an immutable versioned snapshot.

### Manual acceptance scenarios

- **Unseen natural-language requirement:** start a new draft and ask for an arbitrary line item with its quantity, unit, specifications, and delivery requirement. Verify it appears in the Line items tab and after a browser refresh. The line and chat should be present in SQLite through the API response for that conversation.
- **Unknown quantity:** request a line without quantity. Confirm the quantity stays blank, a clarification is asked or the missing-field blocker appears, and publish remains disabled.
- **Spreadsheet import:** attach an XLSX with a missing quantity and send an explicit import request. Confirm the report identifies the affected source row and leaves the existing draft intact. Upload a corrected file to try again.
- **Date-only deadline:** enter a date without a time. Confirm SourceIQ proposes 17:00 in the configured business timezone, stores the equivalent UTC instant, marks the time assumption as unconfirmed, and requires approval before publishing. Refresh and verify that the displayed business-local time is unchanged.
- **Assumptions:** ask the co-pilot to propose a term. Confirm it appears as unapproved and publishing stays blocked until you approve or replace it.
- **Versioned publish:** complete all required values, clear assumption blockers, publish and confirm. Verify the draft changes to a published version and its content remains visible after refresh.

## Run checks

```powershell
# Frontend production build
Set-Location F:\sourceiq\frontend
npm run build

# Backend tests
Set-Location F:\sourceiq\backend
..\.venv\Scripts\python.exe -m pytest tests -q
```

Current datetime regression run: 31 backend tests passed (one existing Starlette/httpx deprecation warning); the frontend TypeScript production build passed. A live configured-model run generated and persisted a detailed RFx deadline, changed the commercial duration from 12 to 18 months, and imported all 30 lines from the synthetic buyer-side requirement data.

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

## Phases 8–15 execution status — December 3, 2026

Work has proceeded at the buyer's direction without waiting at phase approval gates. This does not mean the phases are accepted or release ready. Phase 8A–8D, 9–12 have implementation evidence in `docs/PHASE_8_TO_15_EXECUTION_TRACKER.md`; the latest full backend suite passed 177 tests and the frontend production build passed. Phase 14 screenshot UAT is blocked because the selected Chrome session and local dev services could not be reached. Phase 15 demo/submission notes are drafted, not complete. Release remains NO-GO due Phase 7 live extraction/evidence gaps, absent app authentication/tenant boundary, no final live analyst call, and no full golden journey.

See `docs/PHASE_13_QA_REPORT.md`, `docs/PHASE_14_UX_AUDIT.md`, and `docs/PHASE_15_SUBMISSION_READINESS.md`.
