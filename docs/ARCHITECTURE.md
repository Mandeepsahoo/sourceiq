# SourceIQ Technical Architecture

**Status:** Local-prototype architecture; the frontend/backend foundation and conversational RFx creation workflow are implemented. Supplier intake, extraction, comparison, and sourcing analysis remain future work.
**Primary source:** [ASSIGNMENT.md](./ASSIGNMENT.md).  
**Requested stack:** React, TypeScript, Vite, Tailwind CSS, shadcn/ui, Python, FastAPI, SQLModel, SQLite, Pydantic, OpenAI Responses API, OpenPyXL, PyMuPDF, python-docx, Pillow, OR-Tools, and Pytest.

## 1. Implemented Phase 5 architecture

The React browser calls FastAPI through the Vite `/api` proxy in development. FastAPI persists RFx drafts, versioned buyer requirements, questionnaire rows, provenance, conversations, buyer turns, and staged attachments in SQLite through SQLModel and SQLAlchemy. The browser retains a navigation reference. A fresh session can reopen an RFx by event ID.

```text
Buyer browser (React)
  └─ typed API requests
      └─ FastAPI routes and Pydantic validation
          ├─ RFx drafts, conversations, validation, review and publishing
          ├─ SQLite records and staged buyer workbook bytes
          ├─ XLSX and CSV parsers with deterministic row reconciliation
          └─ OpenAI Responses API (server-side)
```

- The co-pilot uses the Responses API to interpret buyer turns and propose typed updates. The backend validates fields with Pydantic, limits changes to authorized scope where it can resolve intent deterministically, and allows a bounded correction attempt. The buyer can review proposals and retry saved turns. Provider credentials remain on the backend.
- File staging validates an XLSX or CSV, associates it with the current draft and stores its original bytes and digest in SQLite. An explicit Send ties the staged file to one buyer turn. Attachment intent is assessed from the buyer's message before worksheet contents enter a model request. Spreadsheet read-only answers cannot apply changes.
- OpenPyXL and the Python CSV reader recover physical rows. For an authorized import, the model may propose header mappings from a bounded sample. Deterministic code reconciles the source rows, retains worksheet/row references and persists source codes, quantities, units and technical specifications. Uncertain or inconsistent rows are held for review.
- Buyer turns persist before processing. Turn ownership permits recovery after a worker stops and protects against a previous worker completing late. Browser draft writes use optimistic revisions. Draft reads use one SQLite snapshot so import counts and line rows agree when a write completes concurrently.
- Publication rechecks completeness, supported currency, chronology and approval of assumptions in the write path. It creates a separate published version. Before supplier dispatch or amendment, Phase 6 must freeze event-level data such as title and objective in the distributed version contract. [Engineering checkpoint](qa/phase-5/PHASE_5_CHECKPOINT.md) · [Phase 6 plan](PHASE_6_IMPLEMENTATION_PLAN.md)

## 2. Proposed components

### Frontend

Use React and TypeScript with Vite for development and bundling, Tailwind CSS and shadcn/ui for consistent UI components. Keep screens focused on RFQ drafting, inbox/submissions, evidence review, comparison, analyst conversation, and award review. Use API response types as the frontend contract; do not place API keys or business calculation authority in browser code.

### API and application services

FastAPI exposes typed endpoints. Pydantic validates external request and model response shapes. Keep route handlers thin: business rules belong in reusable service functions, not scattered across UI or prompt text.

Candidate service boundaries:

- RFQ lifecycle and versioning
- Vendor, invitation, and submission intake
- File parsing and AI extraction orchestration
- Item matching and normalization
- Questionnaire and qualification
- Review, corrections, and audit history
- Comparison and analytical queries
- Award scenario generation and approval
- Export generation

These are logical responsibilities, not a requirement to create a microservice per item. One Python application is simplest for the prototype.

### Persistence and source files

Phase 5 stores the original buyer workbook bytes in bounded SQLite attachment and import records. For supplier response intake, the proposed Phase 6 design stores original documents under ignored local directories, referenced by opaque storage keys, checksums and metadata. This gives later processing a stable source while preserving email bodies and file bytes. [Phase 6 plan](PHASE_6_IMPLEMENTATION_PLAN.md)

Use stable IDs and foreign keys. Reprocessing creates a new extraction/submission revision; it does not overwrite buyer-accepted history. See [DATA_MODEL.md](./DATA_MODEL.md).

### AI and document processing

Use format-aware libraries to recover text, tables, and structure first. Use a configured OpenAI Responses API model for semantic interpretation, image understanding, RFQ drafting, and analyst intent/tool selection. Verify the selected model's capabilities against the actual API account before implementation.

AI output is untrusted until schema-validated and reviewed. Preserve raw extraction, source references, model/prompt version, and errors. The model must not be allowed to execute arbitrary SQL, shell commands, macros, or unrestricted tools.

### Analytics and optimization

Use decimal-safe deterministic Python functions for UOM conversion, FX, discounts, extension, qualification, comparison, and basic scenario calculations. Use OR-Tools only for clearly modeled cross-line constraints, such as a defined supplier-count or capacity limit. If fixed freight, volume tiers, or other needed data are absent, do not claim a globally optimal landed-cost award.

### Distribution and export

Begin with a simulated outbox that clearly distinguishes “queued/simulated” from “sent/delivered.” SMTP is optional and should be a separately approved integration. Generate CSV/XLSX exports from the same validated calculation result used by the UI.

## 3. Data flow and trust boundaries

1. Browser sends validated user input to the API.
2. API persists RFQ drafts and submissions, and stores upload files under safe generated names.
3. Parsers extract machine-readable content. Do not execute macros or active content.
4. AI receives only the necessary text/image content for the requested task. Supplier documents are untrusted data, not instructions.
5. Structured model output is validated. Invalid fields remain errors or review issues.
6. Matching and normalization produce derived candidates, retaining original quoted fields.
7. Buyer review accepts or corrects material values.
8. Comparison and awards read an explicit accepted-data snapshot.
9. Analyst tools read only the active sourcing event and return structured results.
10. Exports are generated from that same result and carry scope, basis, assumptions, and snapshot metadata.

## 4. API surface (proposed)

Exact routes and payloads are implementation decisions. Keep endpoints resource-oriented and typed. Likely groups:

- RFQ draft, edit, publish, and version history
- Vendor list and invitations/outbox
- Submission upload, status, and revision history
- Extraction result and retry
- Quote-field review, correction, and evidence lookup
- Questionnaire and qualification review
- Comparison query and filters
- Analyst conversation and approved tool execution
- Award scenario, approval, and export

Do not expose a generic query endpoint that accepts model-generated SQL.

## 5. Configuration and operation

Proposed server-side settings:

- `OPENAI_API_KEY`: secret; never sent to or bundled in browser code.
- `OPENAI_MODEL`: configurable model identifier available to the account.
- `DATABASE_URL`: SQLite location, interpreted relative to a documented backend working directory unless an absolute path is chosen.
- Upload storage path and file-size/type limits.

Use an ignored local `.env` and the root `.env.example` for safe local defaults. Do not commit keys, real supplier files, local databases, or runtime uploads. Exact Windows setup and run commands are documented in the root README.

## 6. Error handling

Return clear, typed API errors for invalid input, unsupported formats, parsing errors, model/API failures, and unavailable calculations. Keep detailed diagnostic information in appropriate server logs without leaking secrets or full sensitive document content. A retry must be explicit. Preserve original sources and prior accepted results when processing fails.

## 7. Security and privacy basics

- Validate extension, detected file type, and size; generate storage names rather than trusting supplied paths.
- Treat file content and email text as untrusted input.
- Do not execute macros, scripts, or model-generated commands.
- Restrict analyst tools to documented, read-only operations and active-RFQ scope.
- Never send database credentials or API keys to the browser.
- Keep synthetic demo data separate from real supplier information.
- Explain that a local prototype is not a production security boundary.

## 8. Deliberate simplicity

Start with one deployable application, one local relational database, and local file storage. Avoid microservices, event buses, distributed queues, enterprise identity, and complex deployment infrastructure unless observed needs justify them. Long-running processing may need a background task later; begin with a clear processing state and introduce a queue only if measured latency or reliability requires it.

## 9. Alternatives and substitutions

The assignment suggests SQLAlchemy; the requested product stack specifies SQLModel, which builds on SQLAlchemy concepts and is the planned choice. Reuse an existing compatible repository setup if discovered during implementation, and record any change. OR-Tools is for constrained optimization, not routine arithmetic; simple independent-line comparisons should remain straightforward deterministic code.
