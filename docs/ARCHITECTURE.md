# SourceIQ Technical Architecture

**Status:** The local prototype implements buyer RFx drafting, versioned publication, simulated supplier distribution and raw response intake. Phase 7 adds source-backed extraction for XLSX, PDF, DOCX, captured email and image quotations plus questionnaire and supporting-document observations. Comparison, normalization, qualification, analyst scenarios and awards remain outside Phase 7.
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
- Publication rechecks completeness, supported currency, chronology and approval of assumptions in the write path. An explicit buyer review creates a separate version that freezes title, objective, category, scope and the existing version fields. A revision copies the issued requirements into a new working draft and preserves the earlier conversation and distributed package. [Engineering checkpoint](qa/phase-5/PHASE_5_CHECKPOINT.md)

### Phase 6 distribution and response boundaries

- `distribution.py` exposes typed version, preview, simulated dispatch, inbox, upload, association and download routes. `rfx_versions.py` builds issued snapshots and revision lineage. `supplier_mail.py` packages the issued lines, questionnaire and terms and implements the simulated provider. The provider creates mailbox records on the server and makes no external email calls.
- The issued supplier projection excludes buyer-only notes and broader demand. Publication and dispatch check supplier-facing text for internal disclosures. Unsafe legacy invitations retain their stored evidence while the application blocks their preview, redistribution and download.
- `rfx_rules.py` validates SKU uniqueness, supported units and structured procurement quantities. Supplier exports retain original SKU quantities and calculate indicative site quantities with deterministic rounding. Dispatch records each supplier's outcome separately and retries the same invitation ID without duplicating successful sends.
- Published co-pilot review passes the issued snapshot and persisted invitation facts to the configured OpenAI Responses API without tools. It withholds unsafe legacy commercial content and does not persist review questions, replies or RFx changes.
- `supplier_intake.py` binds an accepted raw response to its issued version and supplier. An unmatched record retains its original body, attachments and receipt time until the buyer confirms an association. Per-version invitation uniqueness and message identity protect against replay. Explicit quotation revisions refer to their predecessor. Lateness uses receipt time and the targeted version's UTC cutoff.
- `supplier_documents.py` performs bounded format checks, preserves original bytes under ignored SHA-256-addressed storage, and verifies size and checksum on download. Each message retains its own attachment references, including repeated files. Downloads resolve through event, message and document identifiers. The UI renders original mail as text.
- The Phase 7 handoff supplies the accepted response ID, RFx version, supplier, original email, safe document identifiers and keys, processing state and revision. The intake service never writes extraction, price, qualification or award data.

### Phase 7A extraction boundary

- `extraction_jobs.py` checks the original response association and attachment hashes through the Phase 6 handoff. A short SQLite transaction claims an extraction attempt. The worker releases that transaction before parsing or calling OpenAI and commits the terminal status with its result and evidence. An expired or stopped worker's attempt can be retried without discarding history.
- `document_extraction.py` parses bounded text segments, sends only those segments to the server-configured Responses model and validates output using `extraction_schema.py`. Provider credentials, RFx private notes, historic pricing, and evaluation answer keys stay outside the extraction input. No model tools are configured.
- The existing supplier message page displays source processing and evidence. Raw candidate values and their original evidence remain separate from future matching, normalization, qualification and awards. See the [extraction contract](EXTRACTION_SCHEMA.md).

### Phase 7B Excel adapter

- `excel_extraction.py` reads worksheet and cell structure, formula caches and original formatting. The provider receives bounded focus rows and nearby headings plus narrowly selected issued RFx context. Every returned citation is scoped to an actual input cell ID, then checked against the parsed workbook. Explicit column headings distinguish buyer demand from supplier quantity and support price basis without mapping SKUs or converting prices.
- An Excel run records completed row groups and progress heartbeats in the existing extraction history. It preserves raw attempts even if a batch fails. The existing buyer inbox presents raw price, currency, unit, commercial terms, review flags and source coordinates. [Phase 7B implementation report](PHASE_7B_IMPLEMENTATION_REPORT.md)

### Phase 7C PDF adapter

- `pdf_extraction.py` uses PyMuPDF to read bounded page text blocks, table cells, row relationships and real PDF coordinates. It renders each processed page to a bounded PNG for the configured multimodal Responses model. An image-only page can yield candidate observations, but its citations remain unverified and require buyer review. Page parsing or model failures are retained as partial coverage issues.
- `document_extraction.py` sends page groups through the existing strict `DocumentExtraction` schema, evidence checker and attempt history. Quoted table rows are reconciled against their source row; priced rows omitted by an incomplete response receive at most eight smaller recovery groups. Duplicate rows are not counted twice, while conflicting observations remain visible. Annual quantity columns are not accepted as supplier-offered capacity.
- The same extraction job and inbox persist raw attempts, typed observations, checked or unresolved evidence, page coverage and retry lineage. The buyer can navigate safe server-rendered PNG previews and download immutable original PDF bytes. The application does not embed an active supplier PDF as a browser document. PDF extraction does not perform SKU matching, cost normalization or award eligibility. [Phase 7C implementation report](PHASE_7C_IMPLEMENTATION_REPORT.md)

### Phase 7D Word and image adapters

- `parse_docx` preserves body order across paragraphs and tables, table cell coordinates, heading context, and section headers/footers. Large tables are sent in bounded row groups with header and surrounding paragraph context; output lines must cite cells in their assigned focus rows. Unsupported Word package features are reported for original-file review.
- JPEG and PNG are decoded with Pillow under size and pixel limits. The original image bytes go to the configured multimodal Responses API. Dimensions, color mode and EXIF orientation are recorded; no OCR or image transformation is claimed. Image-only evidence is marked unavailable for text verification and remains buyer-review required.

### Phase 7E response context and multi-document observations

- Extraction receives only the published RFx context needed to interpret supplier response scope and questionnaire question identifiers. It does not receive independent ground-truth answer records. The source role comes from intake metadata, is passed to the model and is exposed in the response activity API and UI.
- Only a questionnaire source or captured email source can populate `questionnaire_answers`. Other source roles may retain source-backed documentary facts, but proposed questionnaire answers are withheld with an actionable processing issue so a buyer can reclassify and reprocess the original.
- Group pricing, prior-quotation references and amendment statements have separate typed structures. Cross-document differences are surfaced as review-required observations; processing order never chooses the accepted value. Unresolved history is not used as current pricing.
- For captured email bodies, generic source-text heuristics locate explicitly itemized candidate price rows. If the first valid structured response omits those rows, at most four focused model recovery batches of four rows are allowed. Recovered lines require an explicitly source-backed item identity and price on the same segment. Anything still missing remains a visible issue.

### Phase 7F/7G integrated buyer workspace

- The existing Response Inbox and Document Intelligence workspace display original source links, source roles, per-format progress, raw quotation observations, questionnaire answers, group pricing, historical references, amendments, field evidence and review issues. Retry and reprocessing create new source-run history; source bytes remain immutable.
- The common strict schema version is `7g.1`. The current end-to-end scope is observation extraction and buyer review. Final SKU acceptance, normalization, qualification decisions, price comparison, optimization and award execution are not implemented here.
- Actual live smoke runs use the configured OpenAI Responses model and a temporary isolated SQLite database. Raw source runs, typed results, evidence, statuses and latency/token metadata are persisted during the run. Ground truth is read only by the separate offline evaluator in `backend/tests`.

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

Phase 5 stores original buyer workbook bytes in bounded SQLite attachment and import records. Phase 6 stores inbound and outbound document objects under the database directory's ignored `supplier-objects/` folder by default. `SUPPLIER_STORAGE_DIR` can override that directory. A full post-intake backup must include the SQLite database and its supplier object directory. [Phase 6 implementation report](../PHASE_6_IMPLEMENTATION_REPORT.md)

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

# Phase 10 analyst boundary

`analyst_api.py` pins a persisted conversation to an event, published RFx version, and ComparisonSnapshot. The AI can select only strict-schema functions implemented by the application; `_execute_tool` reads the validated `ComparisonData` payload and rejects unknown functions/arguments. Numeric results are produced in the comparison service and returned unchanged in the grounded answer context. AnalysisRun and AnalystMessage persist conversation history and the snapshot fingerprint. This boundary is scoped but not authenticated: the application still lacks a tenant/user authorization model. See `PHASE_10_IMPLEMENTATION_REPORT.md` for actual checks and limits.
