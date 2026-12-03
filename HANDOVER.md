# SourceIQ — Engineering Handover

The original [Aerchain assignment](./docs/ASSIGNMENT.md) remains the product source of truth. Phase 5 received Product Manager UAT acceptance and Phase 6 distribution/intake is implemented. Phase 7A–7G extraction is implemented in the working tree but is **not release-accepted**; see the [Phase 7 exit report](./docs/PHASE_7_EXIT_REPORT.md) and [live evaluation](./docs/qa/phase-7/AI_EXTRACTION_EVALUATION_REPORT.md). Phase 8 has not started. The [Phase 5 checkpoint](./docs/qa/phase-5/PHASE_5_CHECKPOINT.md) remains the Golden RFQ reference.

## 1. Project overview and objectives

SourceIQ is a local prototype for AI-assisted strategic sourcing of corrugated packaging. The intended workflow is: create and publish a versioned RFx; receive supplier documents in varied formats; extract and review evidence; compare normalized bids; answer questions from accepted data; and prepare buyer-approved award scenarios.

The demo scope is one annual RFx with 30 distinct line items, five fictional suppliers, questionnaire requirements, and approximately INR 4 crore historical annual spend. The buyer remains responsible for accepting extracted data and approving decisions. AI interprets; deterministic code must calculate, validate, and enforce business rules.

## 2. Current architecture and technology

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, locally implemented shadcn-style UI components, React Router.
- **Backend:** Python FastAPI, SQLModel, SQLAlchemy, Pydantic settings/validation, SQLite.
- **AI:** Server-side OpenAI Responses API, configured by environment, with structured output and schema-validated `update_rfx_draft` function calls.
- **Documents and demo data:** OpenPyXL, PyMuPDF, python-docx, Pillow, ReportLab, Python email parsing.
- **Tests:** Pytest and FastAPI TestClient; no dedicated frontend test runner is currently configured.
- **Development integration:** Vite proxies `/api` requests to `http://127.0.0.1:8000`. The browser does not receive the OpenAI key.

The intended design is one application/API with local SQLite and local fixtures—not microservices. AI output is untrusted until validated and, where required, approved by the buyer. See [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md).

## 3. Repository structure

```text
sourceiq/
├── AGENTS.md                   # Coding/product rules (some status text is stale; see §10)
├── HANDOVER.md                 # This transfer document
├── README.md                   # Setup, run, demo, and test instructions
├── .env.example                # Safe configuration template; no real key
├── start-dev.ps1               # Opens backend and frontend terminals
├── docs/                       # Product, UX, architecture, and delivery plan
├── backend/
│   ├── app/                    # FastAPI app, SQLModel models, RFx API, datetime utilities
│   ├── data/                   # Local SQLite database (ignored by Git)
│   ├── fixtures/source_documents/
│   ├── scripts/                # Synthetic data generator, reset, OpenAI smoke test
│   ├── tests/                  # API, RFx and dataset tests
│   └── tests/fixtures/ground_truth/
└── frontend/
    ├── src/components/         # App shell and shared UI components
    ├── src/lib/                # API client and utility functions
    ├── src/pages/              # Events, empty RFx creation, co-pilot
    └── vite.config.ts          # `/api` proxy to FastAPI
```

Core backend files: `backend/app/main.py`, `models.py`, `database.py`, `config.py`, `rfx_copilot.py`, `datetime_utils.py`, and `sql_types.py`. Root product rules are in [AGENTS.md](./AGENTS.md).

## 4. Roadmap and phase-wise progress

Use the current delivery status in [the build plan](./docs/BUILD_PLAN.md). Original assignment roadmap numbering overlaps the later delivery-phase labels; the table below is updated to distinguish what is complete.

| Build-plan phase | Scope | Verified status |
|---|---|---|
| Delivery increment | Current status |
|---|---|
| Application foundation and buyer RFx drafting | Implemented; Phase 5 UAT accepted. |
| Supplier distribution and response intake | Implemented; simulated distribution and immutable raw intake. |
| Phase 7A–7G document intelligence | Adapters and review UI implemented; **NO-GO** pending final live provider replay, evidence remediation and browser UAT. |
| Phase 8 comparison/normalization/analyst/award | Not started. |

The current Phase 5 delivers the buyer RFx co-pilot. Current Phase 6 covers RFx distribution and supplier response management. Phase 7 uses real OpenAI extraction for XLSX, PDF, DOCX, images, captured email and text, with persistent source runs and review evidence. Comparison and sourcing decisions remain pending Phase 8.

## 5. Completed and verified functionality

- Desktop-first app shell, sourcing-event list, and RFx creation route.
- FastAPI health and event list/create endpoints, SQLite initialization, API client, and Vite proxy.
- Persistent RFx co-pilot conversation and editable draft state: scope, line items, questionnaire, and commercial terms.
- Real Responses API calls with structured output, validated draft-update tool arguments, multi-turn context, and spreadsheet interpretation.
- Buyer-provided vs proposed-assumption provenance, approval workflow, required-field blockers, explicit publish confirmation, and versioned RFx snapshot.
- `.xlsx` import keeps unknown values unknown and now validates that the number of mapped rows equals the number of non-empty data rows.
- Reproducible fictional buyer/supplier demo fixture generation. Live seed contains buyer requirements, vendor master profiles, questionnaire definitions, and historical records—not extracted supplier quotes, questionnaire answers, or award results.
- Source-backed supplier extraction with strict structured output, field evidence, raw model attempts, immutable source files, and explicit review issues. Extraction results persist only after processing and are not seeded.
- Datetime fix described in §7.

The live co-pilot and spreadsheet import require a valid configured API credential and accessible model. Tests use isolated fakes for deterministic unit/API coverage; those fakes are not the runtime assistant.

## 6. Pending functionality

Phase 7 extraction is present but its release gate is not accepted. Remaining Phase 7 work includes the corrective actions in [the exit report](./docs/PHASE_7_EXIT_REPORT.md):

- Complete a final five-supplier real API replay after provider rate limits reset; validate rate-limit retry with a live call.
- Resolve/review the missing and ambiguous image rows and invalid source citations.
- Run browser UAT against the frontend on port 5174.

Future Phase 8 work includes:

- Persisted buyer acceptance/correction of extraction values, revisions and qualification decisions.
- Matching supplier lines to RFx lines; unit/currency/discount/freight normalization.
- 30-line/five-vendor comparison and deterministic totals.
- Real conversational analyst tools scoped to accepted event data.
- Single-vendor/split-award scenarios, constraints, feasibility, and buyer approval.
- CSV/XLSX exports, frontend automated tests, and release/demo hardening.

These are requirements or fixture groundwork, not current runtime features.

## 7. Phase 5 datetime persistence bug and fix

The reported 500 occurred when `_apply_patch()` parsed a date-only `response_deadline` using `datetime.fromisoformat()`. That produced naive midnight, which failed SQLModel's timezone-aware datetime validation during autoflush.

Implemented:

- `backend/app/datetime_utils.py`: parses ISO dates/datetimes, accepts `None`, rejects invalid formats, interprets naive timestamps in the configured business timezone, preserves aware instants, and returns UTC for stored deadlines. Calendar delivery dates remain `date`.
- Date-only deadlines use the proposed local time from `RFX_DATE_ONLY_DEADLINE_HOUR` (default 17:00, `Asia/Kolkata`), create a separate unconfirmed provenance assumption, and block publication until approval. This is an explicit product assumption, not midnight UTC.
- `backend/app/sql_types.py` and `backend/app/models.py`: timezone-aware application fields and UTC SQL storage. SQLite drops timezone metadata; loaded naive SQLite datetimes are therefore interpreted as UTC. Existing data was preserved; no database reset or rewrite was done.
- `backend/app/config.py` and `.env.example`: validated `RFX_BUSINESS_TIMEZONE` and bounded `RFX_DATE_ONLY_DEADLINE_HOUR`.
- Frontend deadline editor formats the UTC instant into the API-reported business timezone.
- RFx persistence helpers roll back failed commits/flushes and log stage, exception class, and safe database code without logging buyer prompts, SQL parameters, or credentials.

There are no typed contract commencement/end date fields today; contract duration is currently commercial-term text. Do not claim those contract dates are normalized until introduced as typed fields.

## 8. Test and execution evidence

Re-run on the handover snapshot:

- Backend: `..\.venv\Scripts\python.exe -m pytest tests -q` from `F:\sourceiq\backend` — **31 passed**, one Starlette/httpx TestClient deprecation warning.
- Frontend: `npm run build` from `F:\sourceiq\frontend` — **passed** (`tsc -b` and Vite production build).
- Python compilation and `git diff --check` — passed in the preceding implementation verification.
- Live Responses API checks on isolated temporary SQLite databases: detailed draft persisted an aware deadline; a follow-up changed the commercial duration from 12 to 18 months; live AI import mapped **30 of 30** buyer requirement rows. These were focused workflow checks, not extraction accuracy tests.
- API/UI restart check previously passed: health endpoint returned OK, RFx page returned HTTP 200, and a saved date-only deadline survived backend restart/browser refresh and displayed as 17:00 Asia/Kolkata.

The working frontend used port 5174 for the checkpoint. Isolated browser runs exercised the Vite proxy and backend process restarts independently of the working services. Refer to the checkpoint for current test evidence.

## 9. Environment configuration (no secrets)

The backend reads the repository-root `.env` and environment variables through `backend/app/config.py`. `.env.example` contains placeholders only. A local `.env` exists but its contents were deliberately not read or copied here.

Relevant settings:

- `APP_NAME`
- `DATABASE_URL` (default `sqlite:///./data/sourceiq.db`)
- `CORS_ORIGINS` (JSON list)
- `OPENAI_API_KEY` (server-side secret; never expose or commit it)
- `OPENAI_MODEL` (must be accessible to the configured account and support the Responses API features used)
- `RFX_BUSINESS_TIMEZONE` (default `Asia/Kolkata`)
- `RFX_DATE_ONLY_DEADLINE_HOUR` (default `17`)

README requires Windows PowerShell, Node.js 20.19+ or 22.12+, and Python 3.11+ 64-bit. Local commands have been verified with the repository `.venv`; do not assume globally installed Python dependencies.

## 10. Known issues, unresolved decisions, and technical debt

- **Stale instructions:** `AGENTS.md` still says AI workflows are not implemented and lists an older scope/status. It also says to seek approval before the next build increment. Update its status carefully before a new implementation; preserve its trust rules.
- **Worktree is not clean:** many tracked files are modified and several application/test/fixture files are untracked. Changes from earlier work are not necessarily committed. Inspect `git status --short` and diffs before editing; do not reset, clean, or discard them.
- **Phase terminology conflict:** see §4. Align handover/roadmap wording when editing related docs.
- **Product choices remain open:** FX rate/source/date, comparison basis (pre-tax vs landed), mandatory qualification evidence/rules, award objective/constraints, and simulated vs real RFx distribution. See “Decisions requiring product-owner review” in `docs/PRD.md`.
- **Prototype limitations:** local, single-workspace setup; no production authentication/authorization or multi-tenancy; no real SMTP/enterprise integrations; no production hosting or security boundary.
- **Coverage limitations:** no dedicated frontend test runner; live-model checks are network/account-dependent. Phase 7 has live evidence and a separate evaluation report, but the latest final replay was throttled and browser UAT remains outstanding. Comparison, analyst, award, and export accuracy are not implemented.
- SQLite persistence is local-file based. Keep the existing database; `reset_demo --confirm` is destructive and must not be used on user data.

## 11. Product and architectural decisions to preserve

- Treat `docs/ASSIGNMENT.md` as primary product authority.
- Do not seed runtime with extracted quotations, questionnaire answers, or award recommendations. Test ground truth belongs only under `backend/tests/fixtures/ground_truth/`.
- Never fabricate missing quote values/specifications, treat missing as zero, or hardcode analyst answers.
- Preserve original evidence and provenance; AI interprets, deterministic code calculates; buyer review/approval remains mandatory.
- Current synthetic historical baseline is INR 40,000,000.00 and the consistency test verifies quantity × historical rates reconciliation.
- The database generator seeds buyer/master/history data only. Source fixture files are not proof that extraction works.
- Keep secrets server-side. Do not inspect or repeat `.env` contents in handover notes or logs.

## 12. Exact setup and startup commands (PowerShell)

From a repository checkout at `F:\sourceiq`, install only if the existing environments are absent or dependencies need restoration:

```powershell
Set-Location F:\sourceiq
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

Set-Location F:\sourceiq\frontend
npm install
```

Create a local settings file only if none exists, then edit it locally to provide the account-authorized model and key. Never commit it:

```powershell
Set-Location F:\sourceiq
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Start **backend** in PowerShell terminal 1 (the working directory matters for the relative SQLite URL):

```powershell
Set-Location F:\sourceiq\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start **frontend** in terminal 2:

```powershell
Set-Location F:\sourceiq\frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173/events/new`. The optional `.\start-dev.ps1` at repository root opens both processes in separate terminals. Verify with `http://127.0.0.1:8000/api/health`; API docs are at `http://127.0.0.1:8000/docs`.

## 13. Database and initialization

- Default URL: `sqlite:///./data/sourceiq.db`.
- With the documented backend working directory, file: `F:\sourceiq\backend\data\sourceiq.db`.
- `initialize_database()` runs at API startup, creates missing tables, and applies the repository's narrow SQLite schema migrations. It does **not** seed the full demo dataset.
- The latest observed database counts were 4 `sourcingevent`, 4 `rfx_version`, 3 `rfx_conversation`, and 5 `rfx_conversation_message` rows. The added fourth event/version is an incomplete datetime persistence verification draft; do not remove it or reset the database unless the owner explicitly requests that.
- Relative SQLite paths resolve against the process working directory. Start Uvicorn from `backend` or set an explicit absolute `DATABASE_URL`.
- Never run the reset script against this database to “clean up” verification data.

## 14. Demo data and fixtures

- Generator: `backend/scripts/generate_demo_data.py`.
- Safe reset utility (destructive to database records; source fixtures are retained): `backend/scripts/reset_demo.py`. It requires `--confirm`; do not run without explicit owner approval.
- Supplier source files: `backend/fixtures/source_documents/` (synthetic XLSX, PDF, DOCX, image, email, questionnaire/capability/certificate examples).
- Independent truth set for tests only: `backend/tests/fixtures/ground_truth/synthetic_ground_truth.json`. Never load this from runtime AI, extraction, or analytics code.
- To generate/reseed as designed, use a separate disposable DB or obtain approval first:

```powershell
Set-Location F:\sourceiq\backend
$env:DATABASE_URL = "sqlite:///./data/sourceiq.db"
..\.venv\Scripts\python.exe -m scripts.generate_demo_data
```

The generator is intended to seed buyer requirements, supplier master data, questionnaire definitions, and historical spend only. It also generates source fixtures and the isolated ground-truth file.

## 15. API endpoints and integration

FastAPI routes currently present:

- `GET /api/health` — database readiness.
- `GET /api/events` and `POST /api/events` — list/create sourcing event records.
- `POST /api/rfx/conversations` — create an RFx draft/conversation.
- `GET /api/rfx/conversations/{conversation_id}` — load persisted conversation/draft.
- `POST /api/rfx/conversations/{conversation_id}/messages` — real AI turn; requires configured OpenAI access.
- `PATCH /api/rfx/conversations/{conversation_id}/draft` — validated direct buyer edits.
- `POST /api/rfx/conversations/{conversation_id}/assumptions/approve` — explicitly approve a proposed assumption.
- `POST /api/rfx/conversations/{conversation_id}/import` — `.xlsx` requirement import via real AI.
- `POST /api/rfx/conversations/{conversation_id}/publish` — buyer-confirmed, validated version snapshot.

The typed frontend clients are `frontend/src/lib/api.ts` and `frontend/src/lib/distribution-api.ts`; Vite forwards `/api` to FastAPI. Phase 6 distribution/intake and Phase 7 extraction routes are implemented. Comparison, analyst, award and export endpoints are not implemented.

## 16. Phase-wise acceptance criteria

Acceptance gates are in [docs/BUILD_PLAN.md](./docs/BUILD_PLAN.md) and detailed tests in [docs/TEST_PLAN.md](./docs/TEST_PLAN.md):

- **Phase 0:** approved product decisions, reproducible setup, testable foundation, no committed secrets.
- **Phase 1:** live model creates editable draft; edits persist; publish is explicit/versioned; invalid output and outages are visible.
- **Phase 2:** one real supplier/file format extracts to reviewable evidence; changed source changes re-extraction; history remains traceable.
- **Phase 3:** accepted quote compares correctly to canonical RFx line; currency/UOM/precision/missing-line tests pass; totals reconcile.
- **Phase 4:** five vendors and 30 rows visible; each required format, real image vision, questionnaire/evidence, and exceptions handled.
- **Phase 5 (roadmap analyst/awards):** unseen questions grounded in persisted data via validated tools; missing inputs disclosed; eligibility, coverage, exclusions, and infeasible awards cannot be silently bypassed.
- **Phase 6:** UI/export totals reconcile to same snapshot; repeatable demo, hardening, and remaining release tests pass. Not started.

The datetime repair's test gate is separately verified: date-only `2026-12-10`; naive `2026-12-10T12:00:00`; UTC `2026-12-10T12:00:00Z`; IST `2026-12-10T17:30:00+05:30`; null; invalid dates; saved value after reopening SQLite; transaction rollback; real-model contract change and 30-line import. The detailed prior procurement scenario was exercised as a live model call on an isolated database, not as a checked-in hardcoded assistant response.

## 17. Next immediate tasks

1. Complete the Phase 7 release actions in [PHASE_7_EXIT_REPORT.md](./docs/PHASE_7_EXIT_REPORT.md): successful live retry after rate limiting, evidence/image review, and browser UAT on port 5174.
2. Preserve the Golden RFQ, existing SQLite database, supplier originals and test-only ground truth. Do not begin Phase 8 until Phase 7 is explicitly accepted.
3. Keep any comparison or award workflow on accepted buyer-reviewed data only; do not treat Phase 7 extraction candidates as accepted values.

## 18. Relevant documentation

- Product authority: [docs/ASSIGNMENT.md](./docs/ASSIGNMENT.md)
- Product requirements and unresolved decisions: [docs/PRD.md](./docs/PRD.md)
- User workflows: [docs/USER_JOURNEYS.md](./docs/USER_JOURNEYS.md)
- Architecture: [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md)
- Schema: [docs/DATA_MODEL.md](./docs/DATA_MODEL.md)
- Procurement calculations: [docs/BUSINESS_RULES.md](./docs/BUSINESS_RULES.md)
- AI boundaries/workflows: [docs/AI_WORKFLOWS.md](./docs/AI_WORKFLOWS.md)
- Edge cases: [docs/EDGE_CASES.md](./docs/EDGE_CASES.md)
- UX guidance: [docs/DESIGN_SYSTEM.md](./docs/DESIGN_SYSTEM.md)
- Acceptance and regression tests: [docs/TEST_PLAN.md](./docs/TEST_PLAN.md)
- Milestones: [docs/BUILD_PLAN.md](./docs/BUILD_PLAN.md)
- Phase 7 exit status: [docs/PHASE_7_EXIT_REPORT.md](./docs/PHASE_7_EXIT_REPORT.md)
- Phase 7 evaluation: [docs/qa/phase-7/AI_EXTRACTION_EVALUATION_REPORT.md](./docs/qa/phase-7/AI_EXTRACTION_EVALUATION_REPORT.md)
- Phase 7D/7E/7F/7G reports: [7D](./docs/PHASE_7D_IMPLEMENTATION_REPORT.md), [7E](./docs/PHASE_7E_IMPLEMENTATION_REPORT.md), [7F](./docs/PHASE_7F_IMPLEMENTATION_REPORT.md), [7G](./docs/PHASE_7G_IMPLEMENTATION_REPORT.md)
- Setup and demo runbook: [README.md](./README.md)
- Permanent repository rules: [AGENTS.md](./AGENTS.md)

## 19. Assumptions and limitations

- This is a local single-workspace prototype with fictional vendors/data; it is not production-ready or a production security boundary.
- OpenAI access, model permissions, network, and billing are external prerequisites for live AI turns/imports. The key must remain server-only.
- A date-only response deadline's 17:00 local time is a proposal requiring buyer confirmation, not a buyer-provided time.
- SQLite's datetime storage does not preserve timezone metadata; application hydration interprets stored naive timestamp strings as UTC.
- Synthetic quote documents are processed only when a supplier response is explicitly processed. Ground truth remains under backend tests and is not passed to runtime extraction.
- Existing product decisions about FX, commercial comparison basis, qualification, award objective, and distribution remain unresolved.

## 20. Handover safety

The checkpoint backup is an integrity-checked local SQLite copy. Its filename and hash are in the [backup manifest](./docs/qa/phase-5/evidence/checkpoint/database-backup-manifest.json). Preserve the ignored `.env`, local databases, uploaded data and original supplier documents during development. The checkpoint is local. A remote push requires approval.
