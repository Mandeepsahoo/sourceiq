# SourceIQ Phased Build Plan

Hosting preparation: added root Vercel multi-service configuration for the FastAPI and Vite services, ordered `/api/*` then frontend catch-all routing, and removed the localhost API-doc link. Vercel import failure was confirmed as `OSError: [Errno 30] Read-only file system: '/var/task/data'`; the Vercel Linux runtime detects `/var/task` and relocates SQLite and upload scratch paths, including environment-supplied SQLite paths under `/var/task`, to `/tmp/sourceiq/`. Local defaults stay unchanged. This allows function startup only; `/tmp` is volatile and not shared, so managed PostgreSQL plus durable object storage or the Render persistent-disk backend is still required for dependable sourcing records. See [HOSTING.md](HOSTING.md). No cross-service binding is needed because the browser calls the same-origin public API path. Frontend TypeScript/Vite production build passed before this backend-only change. Keep Vercel Deployment Protection enabled because the app has no app-level authentication.

**Current status (December 3, 2026):** Phases 1–6 remain implemented. Phase 7A–7G is implemented but **NO-GO** pending credit-restored live evaluation, image/evidence review and full supplier-response UAT. At the user's direction, Phase 8–15 work has proceeded while those findings remain visible. Phases 8A–8D and 9–12 are implemented in the working tree but not accepted. Latest backend suite: **197 passed**, one deprecation warning. The frontend production build passes. Phase 14 screenshot audit is blocked: the CUA bridge fails initialization, and elevated agent-browser auto-connect found no running Chrome debugging endpoint. Phase 15 submission notes and the [PM demo narration script](DEMO_NARRATION_SCRIPT.md) are prepared; the script is not a recording and live analyst output still depends on provider availability. Overall release remains **NO-GO**. See the [Phase 7 exit report](PHASE_7_EXIT_REPORT.md), [Phase 13 QA report](PHASE_13_QA_REPORT.md), [Phase 14 UX audit](PHASE_14_UX_AUDIT.md), [Phase 15 readiness](PHASE_15_SUBMISSION_READINESS.md), [master plan](PHASE_8_TO_15_MASTER_EXECUTION_PLAN.md) and [tracker](PHASE_8_TO_15_EXECUTION_TRACKER.md).
**Goal:** Build one trustworthy vertical slice at a time; follow [PRD.md](./PRD.md) and the original [ASSIGNMENT.md](./ASSIGNMENT.md).

## Original roadmap numbering

The milestones below preserve the original roadmap's feature sequence. The current delivery labels are Phase 5 for the buyer RFx co-pilot and Phase 6 for RFx distribution and supplier response management. The original roadmap's analyst, awards and exports remain later work.

## Phase 0 — Product decisions and repository foundation

**Scope**

- Review unresolved decisions in the PRD.
- Inspect the repository and reuse compatible existing structure.
- Establish frontend/backend setup, environment configuration, secret handling, formatting, and test commands.
- Add a README with accurate local setup instructions and a `.env.example` with placeholders once actual configuration names are confirmed.
- Define a synthetic fixture plan and independent expected-results manifest format; do not seed runtime with extracted answers.

**Exit gate**

- Product owner has confirmed the minimum commercial basis, mandatory qualification rules, FX policy, and delivery simulation.
- Fresh setup starts the empty app and tests can run.
- No real AI keys or supplier documents are committed.

## Phase 1 — RFQ drafting vertical slice

**Scope**

- Implement RFQ draft and version persistence.
- Add real OpenAI Responses API drafting with structured validation.
- Build editable draft/review/publish UI.
- Ask for missing information or explicitly label model proposals.

**Exit gate**

- A live configured model produces a real editable draft.
- Edits persist; publishing is explicit and versioned.
- Invalid output and API failure are visible and recoverable.

## Phase 2 — One supplier, one source format, real extraction

**Scope**

- Implement vendor and submission records, safe upload storage, and status tracking.
- Start with one response format for a working end-to-end slice.
- Parse source material, make a real AI extraction call, validate structured output, retain evidence, and show buyer review/correction.

**Exit gate**

- A changed source price yields a changed extraction after reprocessing.
- Source, extracted value, and review history are traceable.
- Failure never becomes a fabricated successful result.

## Phase 3 — Comparison and deterministic normalization

**Scope**

- Add canonical RFQ line mapping and the comparison view.
- Implement explicit UOM and FX conversions and decimal-safe calculations.
- Distinguish not-quoted from zero and show review blockers.
- Add independently verified unit tests before adding broad document coverage.

**Exit gate**

- One actual accepted quote can be compared correctly and traced end-to-end.
- Currency, unit, precision, and missing-line tests pass.
- UI totals reconcile to deterministic calculations.

## Phase 4 — Five vendors, all required formats, questionnaire and evidence

**Scope**

- Add XLSX, PDF, DOCX, photographed/scanned image, and plain-text email/EML handling.
- Add supporting attachments and questionnaire extraction.
- Add qualification rules, pass/fail/pending, exception review, revisions, and audit history.
- Create synthetic test fixtures covering required variations.

**Exit gate**

- All five vendor slots and 30 requested lines appear in comparison.
- Each required format uses its real parser and AI workflow; the image path uses actual vision.
- Missing, ambiguous, conflicting, and incomplete evidence is surfaced correctly.

## Phase 5 — Conversational analyst and award scenarios

**Scope**

- Define a narrow read-only tool catalogue for the active RFQ.
- Use a real model to interpret unseen questions and choose validated tools.
- Compute answers in deterministic backend code.
- Compare feasible single-vendor and split awards; add OR-Tools only for explicitly modeled cross-line constraints.
- Add evidence-backed scenario review and buyer approval.

**Exit gate**

- Previously unseen questions resolve from actual persisted data.
- Missing inputs lead to clarification or a disclosed limitation.
- Qualification, coverage, exclusions, and infeasible awards are correct and cannot be bypassed silently.

## Original roadmap Phase 6 — Exports, hardening, and demo readiness

**Scope**

- Produce CSV/XLSX exports from the same structured result used by the UI.
- Complete failure/retry, stale-snapshot, accessibility, and privacy handling.
- Run end-to-end tests, document known limitations, prepare the walkthrough recording and one-page decision note.

**Exit gate**

- Export and UI totals reconcile for the same scope and snapshot.
- Fresh setup and the complete demo can be repeated.
- Release gates in [TEST_PLAN.md](./TEST_PLAN.md) are met and evidence is recorded.
- No unmeasured accuracy, time-saving, ROI, or production-readiness claims are made.

## Cross-phase operating rules

- Each phase should end with a working, tested increment; avoid building all layers before the first end-to-end flow.
- Do not introduce unrelated integrations or infrastructure to satisfy hypothetical scale.
- Keep calculation logic separate from prompts and UI display.
- Use mocks only for isolated tests; verify live AI paths using a configured account.
- Keep unresolved product decisions visible and ask for approval before implementing material policy choices.
- Update this plan with actual status, evidence, and blockers as work proceeds. Do not mark a phase complete without its exit-gate evidence.

## Current progress

| Area | Status |
|---|---|
| Product/technical documentation | Created; product decisions remain open |
| Application foundation | Implemented: React/Vite shell, empty event listing and draft creation, FastAPI health/events API, SQLite initialization, API client, environment settings, and development proxy |
| Conversational RFx creation | Implemented: real Responses API, structured response schema, validated draft-update function, persistent multi-turn conversation, spreadsheet import, editable scope/lines/questionnaire/terms, provenance and assumption approval, required-field and buyer-confirmation publication gates |
| Supplier document intelligence (Phase 7A–7G) | Implemented for XLSX, PDF, DOCX, JPEG/PNG, captured email and bounded text. Uses real Responses API extraction, strict schema/evidence checks, immutable originals and review-required issues. Phase 7 remains NO-GO; see exit evidence. |
| Phase 8A–8D mapping, normalization and qualification | Deterministic evidence-gated matching, advisory server-side semantic candidates, dated FX/unit normalization, append-only corrections, a source-matched unconditional line discount, and evidence-gated qualification reviews are implemented in the working tree. Other commercial adjustments remain excluded; Phase 7 evidence, live model verification, populated-inbox UAT, and some exception handling remain open. |
| Phase 9 comparative statement | Versioned comparison snapshots, null-preserving supplier/SKU matrix, qualification status, snapshot-consistent CSV export and review screen are implemented. Gross/net rates and accepted line-discount adjustments appear in the same snapshot and export. Populated-inbox browser UAT and release acceptance remain pending. |
| Phases 10–12 analyst and award governance | Persisted snapshot-scoped analyst with strict read-only tools, deterministic award proposals, reasoned buyer approval and stale-snapshot rejection are implemented in the working tree. Live model behavior, authentication/tenant authorization, browser UAT and expanded constraints remain outstanding. |
| Phase 13 QA | Latest full backend suite: 197 passed, one existing deprecation warning (132.87 seconds); Windows socketpair restriction required running outside the sandbox. Frontend production build passes; no standalone frontend test suite exists. |
| Phase 14 UX audit | Not completed. The buyer-selected Chrome session could not be attached because CUA kernel asset initialization failed; no screenshots are claimed. |
| Phase 15 submission readiness | Storyboard and evidence/limitations package drafted; recording, final browser evidence and complete demo replay are not available. Not complete. |
| Synthetic buyer-side dataset and schema | Implemented: one 30-line annual RFx, 30 historical-spend rows reconciling to INR 40,000,000.00, five fictional suppliers, 15 questions, and empty response/award tables |
| Synthetic vendor fixtures | Implemented: five quotation formats plus questionnaire and supporting documents; test-only ground truth is isolated from runtime code; repeated generation is byte-reproducible |
| Automated tests | Latest full backend suite after exact line freight and legacy snapshot compatibility: 197 passed, with one existing Starlette/httpx TestClient deprecation warning. Frontend TypeScript/Vite production build passed with 1,610 modules. No separate frontend automated test suite is configured. |
| Demo, recording, and decision note | Storyboard and submission notes drafted; end-to-end replay and recording remain outstanding. |

### Phase 7 current exit evidence (December 3, 2026)

Full details and limitations are in [PHASE_7_EXIT_REPORT.md](PHASE_7_EXIT_REPORT.md). Final-source verification: **134 backend tests passed** (one existing Starlette/httpx deprecation warning); the frontend TypeScript/Vite production build passed. The latest five-supplier live OpenAI run was incomplete after 114 HTTP 429 attempts and one timeout; the retry-after fix has automated coverage but no successful post-fix full live replay. Port 5174 was not listening, so browser UAT was not completed. Phase 7 remains **NO-GO** pending a successful post-fix live replay, review of image/evidence gaps, and browser UAT.

### Application foundation increment (approved)

The user approved implementing the application foundation before the sourcing-feature phases. It supplies the frontend/backend startup path and real persistence for empty draft event records only. It does not create line items, vendors, quotations, AI extraction, comparison, or analyst behavior. Verify this increment with the backend test suite, frontend production build, and the manual API-connectivity steps in the root README.

**Verification evidence:** `npm run build` passed; `pytest tests -q` reported 3 passed (with a Starlette/httpx deprecation warning); `npm audit` reported 0 vulnerabilities; live requests to `/api/health` and `/api/events` through the Vite proxy succeeded.

### Synthetic schema and dataset increment

The database now represents the approved sourcing entities, including RFQ versions and lines, historical spend, suppliers, questionnaires, submissions, extracted and normalized quote lines, review records, and award scenarios. The live seed contains only buyer requirements, supplier master profiles, questionnaire definitions, and historical records. Source documents and test-only ground truth are generated into separate fixture directories; no vendor response, extraction result, or award answer is seeded into the application database.

The generated annual historical spend reconciles exactly to INR 40,000,000.00. The backend tests verified schema initialization and migration, pre-response seeding and reset, required document formats and synthetic disclaimers, the intended test-only award-scenario relationships, separation of test oracles from runtime code, and byte-identical source-document regeneration. The live database was reset to the pre-response state after verification.

### Phase 1 — Conversational RFx creation

Implemented a split-screen co-pilot and structured editable RFx draft. OpenAI Responses API is configured from the root `.env`; `OPENAI_API_KEY` is held as a secret setting and never sent to the browser. The co-pilot uses a strict structured response schema and a strict `update_rfx_draft` function whose arguments are validated before database writes. Buyer/assistant messages, draft fields, lines, questionnaire, version state, and field provenance persist in SQLite. An `.xlsx` import extracts worksheet cells and asks the configured model to map them without filling unknown critical values.

AI-proposed values stay unconfirmed; direct buyer edits are marked buyer-provided. Publication is blocked for missing required title/objective/location/deadline/terms, missing line quantity/UOM/specifications, or unapproved assumptions. Explicit browser confirmation creates an immutable versioned snapshot and supersedes the editable version. SQLite migration allows draft quantities to remain null until supplied; null is never converted to zero.

**Verification evidence:** The OpenAI connectivity script made a real Responses API call using the configured model and returned response ID `resp_0c3d1999e334f3de006b0ebb48baa487d0b96d6476a5ccb58a`. A separate live model turn added an arbitrary buyer requirement to an isolated database, and a browser acceptance run showed the new line in the UI and confirmed it was persisted in SQLite. Automated coverage includes validated function calls, persisted multi-turn context, safe line-item merging, spreadsheet row-count validation and unknown-quantity behavior, assumption approval, required-field blocking, explicit confirmation, version snapshots, and legacy database migration. Backend: 31 passed; frontend build: passed.

The smoke test checks connectivity/model access only. It does not certify extraction quality, production readiness, or all model behaviors. Review the manual acceptance scenarios in the root README before further sourcing phases.

### Datetime persistence regression fix

The Phase 5 acceptance blocker was fixed without resetting or rewriting the SQLite database. Procurement date-only values remain calendar dates; deadline timestamps are normalized to aware UTC using `Asia/Kolkata` as the default business timezone. A date-only deadline uses a proposed 17:00 local time, is recorded as an unconfirmed assumption, and blocks publication until approved. SQLite loads existing naive timestamp values as UTC-aware values. The scope editor displays values in the API-reported business timezone, and persistence failures roll back with sanitized diagnostic logging.

**Verification evidence:** 31 backend tests passed, including date-only/naive/UTC/IST/null/invalid cases, invalid-edit preservation, SQLite engine reopen persistence, transaction rollback, and a 30-line import. The frontend production build passed. Live OpenAI Responses API checks on isolated temporary databases successfully generated a draft with an aware persisted deadline, changed the commercial term from 12 to 18 months, and mapped 30 of 30 buyer requirement rows. The target database was not reset. Both services were restarted; after backend restart and browser refresh, the saved deadline loaded as 17:00 Asia/Kolkata while the API and database retained `2026-12-10T11:30:00+00:00`. Existing records remained intact; one clearly unconfirmed date-persistence verification draft was added by the browser check. No Phase 6 work is in scope.

### BUG-P5-002 — Conversational draft validation and recovery

The TC-501 two-turn prompt reproduced the reported HTTP 502 against `gpt-5.4-mini`. The generated `update_rfx_draft` arguments placed `12-month contract commencing on 1 January 2027; monthly deliveries within 7 calendar days of purchase order issuance` in `delivery_date`. The tool schema accepted a string, but the database field represents a calendar date. `normalize_calendar_date()` rejected the prose and the turn rolled back the otherwise valid updates. The same response supplied `2026-12-10T18:00:00+05:30` for the actual supplier deadline. The UTC persistence path works for that input. A later live run exposed a separate schema mismatch when generated questionnaire codes exceeded the backend’s 24-character limit.

The co-pilot now distinguishes single delivery dates, response deadlines and recurring supply terms in the tool schema. It validates independent field groups before applying them and keeps line and questionnaire lists atomic. One bounded Responses API correction can recover invalid groups, including moving a misfiled commercial schedule into terms while retaining valid terms. Remaining failures are attributed to the AI output with field-level feedback. The saved buyer message can be retried directly. SQLite adds one nullable message feedback column while preserving existing history. Buyer review and publication remain separate steps.

Verification covered both captured rejection patterns, partial saves, retry without another buyer message, invalid final AI output, and migration of existing message history. The backend suite passed 37 tests with the existing Starlette/httpx warning. The frontend TypeScript checks and Vite build passed. The final live TC-501 replay saved the warehouse scope, 30 planned SKUs and ply grades, 12-month contract terms, ten questionnaire items with the two named mandatory criteria, and `2026-12-10T12:30:00+00:00`. It left the item list empty pending the buyer’s workbook and asked no follow-up question. In an isolated browser, an unavailable-model error exposed the retry action after refresh, and clicking it did not duplicate the buyer message.

For manual UAT, start a fresh draft and enter the two TC-501 messages. Check the scope, terms and questionnaire against the supplied requirements. The scope panel should show the deadline at 18:00 Asia/Kolkata after refresh. On a previously failed turn, use **Retry saved message** to reuse the persisted buyer input. Existing draft rows remain available for buyer review. Contract timing and recurring delivery are stored in commercial terms because the draft currently has only a one-time delivery date. Qualification enforcement and the other exit-audit findings remain separate work.

### BUG-P5-003 — Buyer requirement spreadsheet reconciliation

OpenPyXL or the CSV reader retains source rows. The configured OpenAI model maps column headers from worksheet profiles and sample cells. Validated mappings drive deterministic copying and reconciliation, with source references on each saved line. The original file, report and new lines commit together. A file digest prevents duplicate imports, and existing codes are reviewed before a different file can be added. A file with unresolved rows leaves the existing draft intact.

Verified 30, 50 and 100 synthetic item imports using real OpenAI. The 30-item controlled input reproduced the old 502 when the importer incorrectly expected 32 items. The revised run saved all 30 with exact codes and quantities and 100% row references. The browser test preserved the draft across refresh and backend restart. The original TC-503 file and filename remain unavailable, so original-file product acceptance is pending. See [Phase 5 exit evidence](../PHASE_5_EXIT_REPORT.md#8-bug-p5-003-follow-up--tc-503-requirement-upload) and [known issues](EDGE_CASES.md#6-requirement-spreadsheet-import-follow-up).

### BUG-P5-004 and BUG-P5-005 — Stage attachments and process on Send

The original file input called the direct import endpoint as soon as a file was selected. A browser reproduction with a typed prompt recorded one imported line and zero chat messages after selection. The attachment button already used `type="button"`. Explicit Send posted only text, so the message never owned an attachment ID. When a direct import succeeded, the model could infer a filename from draft provenance, which was separate from being able to retrieve the uploaded file for the message.

The composer stages one XLSX or UTF-8 CSV, displays upload progress and errors, and allows removal before Send. Upload stores original bytes and metadata without a model call or draft update. Explicit Send atomically links the attachment to the buyer message, checks its RFx and version, and includes parsed worksheet context in the model request. Confirmed buyer import intent uses the existing reconciled row importer. A supplier-looking workbook triggers buyer confirmation and leaves the draft intact. Request IDs and a processing lease prevent duplicate turns and let a failed accepted message be retried without re-entering its prompt or uploading its file again.

**Verification.** The isolated browser test covered empty and typed composers, an upload failure and retry, Send disabled during upload, removal, double-click Send, and refresh. Real OpenAI processed one explicit turn and imported all 30 canonical buyer items from [the generated buyer workbook](../backend/fixtures/buyer_requirements/SYN-BUYER-30_requirements.xlsx). Exact codes, quantities, units, specifications and source rows reconciled. Existing RFx fields were unchanged. The original synthetic supplier quotation prompted for confirmation with no draft change. Backend suite: 52 passed with the existing Starlette/httpx warning. Frontend checks and production build passed. The workbook was generated from the existing buyer seed rather than recovered from earlier TC-503 UAT.

### Phase 5 buyer RFx release gate — December 2, 2026

The audited release remains **NO-GO**. The buyer asked to remediate Phase 5 before supplier distribution. The audit recorded 314 cases, 249 executed, and seven P0 defects. The remediation added deadline and currency publication guards, preserved deadline approvals, made conversational edits and deletions more narrowly scoped, prevented silent loss of workbook rows, and enabled reopening a saved RFx from the event list. The full backend suite passed **67 tests** and the frontend TypeScript and Vite production checks passed. A fresh browser reopened the saved RFx, repeating live safety imports reconciled all 12 source rows across three trials, and the focused browser imported 30 canonical rows exactly.

The historical TC-503 workbook and filename remain unavailable. Outstanding P0 coverage and a complete final-build golden rerun are required for Phase 5 acceptance. Supplier distribution has not begun. [UAT baseline](qa/phase-5/PHASE_5_UAT_REPORT.md) · [Remediation, evidence and manual checks](qa/phase-5/PHASE_5_REMEDIATION.md)

### Quick-chat save regression — December 2, 2026

An older working SQLite database contained `rfx_buyer_turn` without the nullable `attachment_id` added for staged attachments. SQLite table creation leaves existing tables as they are, so saving any new buyer turn against that schema returned HTTP 500 before reaching OpenAI. Startup now adds the missing foreign-key column in place. The migration preserves existing turns and can run on repeated startups.

The failure was reproduced on a copy of the working database. The full backend suite passed **68 tests** with the existing Starlette/httpx warning. The regression test verifies the exact quick-chat prompt, persisted buyer history, and reopening the migrated database. In an isolated browser on the legacy database copy, selecting the quick prompt and clicking **Send** returned HTTP 200 and populated the title and objective using the configured OpenAI integration. The working database passed its integrity and foreign-key checks after the migration. To verify manually, select the corrugated-packaging quick prompt, click **Send**, and check that the co-pilot replies and fills the draft.

### Supplier quotation import guidance — December 2, 2026

The quotation warning invited a yes/no reply, but a text-only follow-up does not associate the earlier workbook with a new import request. The warning now directs buyers to attach their requirements file and send the import instructions in the same message, or enter the requirements they intend to request. Supplier quotations still leave the draft unchanged. The composer and importer regression suites passed **20 tests** with the existing Starlette/httpx warning.

### Phase 5 release gate retest

The buyer confirmed the 588,000-carton annual basis and the 40/35/25 warehouse allocation. QA reconciled all 30 SKU rows and verified the allocation through an isolated publication. The full golden browser replay passed 33 recorded assertions after scoped payment, location and deadline fixes. The full backend suite passed 70 tests with the existing warning, and the frontend build passed. Phase 5 remains NO-GO. A stale tab overwrote a newer edit, a backend restart left an interrupted message unable to retry immediately, one earlier browser import reconciliation remains unexplained, and the historical TC-503 file remains missing. [Release gate retest](qa/phase-5/PHASE_5_RELEASE_GATE.md)

### TC-503 and workbook input boundary

Workbook import authorization is determined from the buyer message before sending worksheet samples to the model. A file with no import instruction leaves the draft untouched. Read-only workbook answers cannot enter the import path. The exact TC-503 prompt imported the canonical workbook 30/30 in a live browser and retained its saved state after restart. Five P0 controls received direct defensive coverage. The original TC-503 file and its diagnostic trace could not be recovered. The full backend suite passed **73 tests**. For manual verification, attach the canonical buyer workbook and submit the import prompt, verify the 30 source references, and refresh the RFQ. [Release gate follow-up](qa/phase-5/PHASE_5_RELEASE_GATE.md#tc-503-and-document-boundary-follow-up)

### Phase 5 closeout retest for stale editing, restart retry and import reads

Browser writes now carry a draft revision. A stale save returns HTTP 412 while retaining the stale tab's form for review. Saved buyer turns track their current worker so a stopped worker's message can be retried immediately. RFx responses read a single SQLite snapshot, which fixes the reproduced split read of an import report and its line items. The full backend suite passed **76 tests**, the frontend build passed, and browser retests passed for two-tab editing, interrupted-turn recovery, and 30/30 exact live imports. To verify the edit guard manually, open the same RFx in two tabs, save in one, then save from the other and confirm it offers **Load saved draft**. Restart recovery was exercised only against disposable services. Historical TC-503 acceptance remains separate. [Closeout evidence](qa/phase-5/PHASE_5_RELEASE_GATE.md#closeout-for-stale-edits-interrupted-turns-and-import-snapshot-consistency)

### Phase 5 product acceptance and engineering checkpoint

The Product Manager completed manual UAT and approved functional progression. The final backend suite passed 78 tests, the frontend build passed, and all 33 live browser assertions passed. The checkpoint preserves the Golden RFQ and local database backup, and records budget and commercial discrepancies for buyer review. The next plan has four slices covering immutable publication, simulated distribution, raw supplier response intake, and revision-aware tracking. Implementation requires approval. [Engineering checkpoint](qa/phase-5/PHASE_5_CHECKPOINT.md) · [Phase 6 plan](PHASE_6_IMPLEMENTATION_PLAN.md)

### Phase 6 RFx distribution and supplier response management

The buyer can confirm publication, preview and simulate supplier invitations, and review per-version inbox and outbox records. The original seeded demo supports the five heterogeneous supplier fixtures. Other versions can receive manual responses, including an original email body without files. Buyer association and revisions preserve evidence and record a history. Associated responses are available to Phase 7 as awaiting extraction. The backend passed 84 tests, the frontend build passed, and the isolated browser replay passed 15 checks. Native file-save capture was canceled by the browser driver. Served original bytes and attachment headers were verified. [Implementation report](../PHASE_6_IMPLEMENTATION_REPORT.md)

### Phase 6 release blocker remediation

Supplier packages exclude buyer-only information. The revised release checks block duplicate SKUs, missing deadlines, unresolved scope, and invalid units or allocation totals. Invitation retry preserves independent supplier outcomes. Published review uses immutable RFx and invitation facts through the OpenAI Responses API. Final focused verification passed 88 backend tests, the frontend production build and 15 browser checks. The buyer approved the canonical workbook as the replacement release source. Working Golden draft v3 reconciled all 30 SKUs and the four mandatory qualifications. Five simulated packages passed reconciliation on an isolated published copy. The working draft awaits buyer publication confirmation. [Remediation report](qa/phase-6/PHASE_6_REMEDIATION_REPORT.md)

### Supplier inbox empty-state guidance — December 3, 2026

The seeded demo is intentionally created as an unpublished draft. In the manual test database it has 30 lines and 15 questions but no response deadline and no published versions, so Distribution and simulated-response controls remain hidden until the buyer saves a future deadline and explicitly publishes. The inbox empty state and button now say this directly. After publication, buyers preview and confirm invitations before simulating five synthetic supplier responses. Existing published RFx versions with different requirements are not eligible for the canned fixture responses; do not bypass the compatibility check. Frontend production build passed after the copy change. Current isolated app API and UI probes returned HTTP 200 on ports 8002 and 5176.

### Phase 8–11 workspace navigation follow-up — December 3, 2026

The SourceIQ sidebar had left Compare bids, Analyst and Award scenarios disabled as “Available in a later build phase,” despite the comparison workspace and APIs being implemented. These entries now route to a published-RFx picker and into the existing version-pinned comparison workspace. Analyst and award links target their sections and show a comparison-snapshot prerequisite when no snapshot has been built. The picker explains that drafts must be published first. In an isolated current published RFx with no responses, the comparison endpoint built a 30-line, five-supplier snapshot (all suppliers correctly `no_response`), the deterministic award endpoint returned a partial proposal with 31 explicit blockers, and analyst conversation creation succeeded. No model turn was sent because the provider was rate-limited. Frontend TypeScript/Vite build passed (1,611 modules); browser visual UAT remains unavailable because the CUA runtime failed initialization.

### Clean PM walkthrough environment — December 3, 2026

Port 8002 now points at a newly seeded pre-response SQLite database at `backend/data/sourceiq-pm-walkthrough-20261203.db`, with a separate empty supplier-object directory. It contains one unpublished synthetic demo RFx, 30 items, five fictional vendors, 15 questionnaire questions and historical-spend fixtures, with zero incoming responses. The prior manual-test copy and original database remain untouched. API health is `ok`, the frontend on port 5176 returns HTTP 200, and the vendor/inbox checks returned 5 vendors and 0 responses. See [PM walkthrough](PM_WALKTHROUGH.md) for verified steps and current provider/feature limits.

### Phase 7A document intelligence foundation

The supplier inbox processes bounded UTF-8 text and already received email bodies with the configurable OpenAI Responses model. Source-specific attempts retain raw model outputs, validated observations, checked excerpts and review issues across retries and response revisions. Final verification passed 103 backend tests, the frontend production build and 15 Phase 6 browser regression checks. A separate live API and browser smoke test extracted a changed source price from ₹37.80 to ₹48.65 and preserved the earlier extraction. One format-specific adapter can be added in Phase 7B once its scope is accepted. [Implementation report](PHASE_7A_IMPLEMENTATION_REPORT.md) · [Extraction contract](EXTRACTION_SCHEMA.md)

### Phase 7B Excel quotation intelligence

The existing response inbox processes native XLSX quotations using OpenPyXL, the configurable OpenAI Responses model and workbook-verified cell evidence. The adapter separates requested from offered quantity and checks formal price-column coverage with bounded recovery. It leaves unresolved conditions visible and preserves original workbooks and raw attempts. The combined backend suite passed 111 tests and the frontend build passed. See the measured live results and Phase 7C readiness assessment. [Implementation report](PHASE_7B_IMPLEMENTATION_REPORT.md) · [Excel evaluation](qa/phase-7b/EXCEL_EXTRACTION_EVALUATION.md)

### Phase 7C PDF quotation intelligence

The common extraction job now processes PDF pricing tables, page text, document-level terms and scanned pages through PyMuPDF and the configured multimodal OpenAI Responses model. It preserves real PDF cell/block coordinates, page coverage and original bytes. Page-image-only values remain unverified, while deterministic row, code, price and quantity-basis checks constrain the model output. The buyer response workspace displays raw quotations, conditional discounts, evidence, page-rendered PNG previews and retry history. Live runs extracted the original 27 Vendor B prices, a changed source price, an independent two-page quote and a mixed scanned/digital quote. The latest runnable backend suite passed 119 tests and the frontend build passed. Two existing fixture-regeneration tests are blocked by the open Vendor A Excel workbook and need rerun after it is closed. See [implementation report](PHASE_7C_IMPLEMENTATION_REPORT.md) and [PDF evaluation](qa/phase-7c/PDF_EXTRACTION_EVALUATION.md). Phase 7D–7G work is now present in the working tree; final Phase 7 acceptance remains NO-GO. See [Phase 7 exit report](PHASE_7_EXIT_REPORT.md).

### Phases 8–10 implementation progress — December 3, 2026

Per the buyer's instruction, implementation continues across the remaining roadmap without waiting at per-phase go/no-go gates. This instruction does not establish acceptance of earlier gates. Phase 7 retains open live-provider and browser evidence. Phase 8A–8D and Phase 9 implementation reports describe working-tree status and limitations. Phase 10 provides persisted, published-version-scoped analyst conversations over an immutable comparison snapshot. The analyst uses server-side Responses API calls with strict allowlisted read-only functions; deterministic services provide numeric results. No unrestricted SQL or mutation tool is exposed to the model.

Latest actual checks: focused Phase 10 backend tests: 2 passed; full backend suite: 165 passed, one existing Starlette/httpx TestClient deprecation warning (102.86 seconds); frontend TypeScript/Vite production build passed (1,608 modules). No live OpenAI turn or browser UAT was executed during this check. See `PHASE_10_IMPLEMENTATION_REPORT.md` and `PHASE_8_TO_15_EXECUTION_TRACKER.md`.

### Phases 11–12 implementation progress — December 3, 2026

Phase 11 added deterministic single-supplier and lowest-eligible-per-line proposals over immutable comparison snapshots. Proposals persist per-line allocations, blockers and provenance and require a reasoned buyer approval. Approval recomputes the current comparison fingerprint and rejects stale proposals. It never sends or executes a supplier award. Phase 12 governance work currently includes this stale-snapshot check and audit trail; broad authorization and full lineage auditing remain open.

Phase 11 focused tests: 5 passed with one existing TestClient warning; frontend production build passed. Full backend suite after the award and staleness changes is pending. See `PHASE_11_IMPLEMENTATION_REPORT.md` and the Phase 8–15 execution tracker.

Phase 12 regression refresh: after adding analyst audit records, persisted tool-lineage reload, scenario reload and stale-fingerprint checks, the full backend suite passed **171 tests** in 140.09 seconds with one existing Starlette/httpx warning. Frontend production build passed. See `PHASE_12_IMPLEMENTATION_REPORT.md` for security limitations, including absent authentication and tenant authorization.

Phase 13 QA after the commercial-term calculation slice and detached-session fix: **180 backend tests passed**, one existing Starlette/httpx deprecation warning (122.60 seconds). Latest frontend build passed with 1,609 modules. Phase 14 browser screenshots could not be captured: CUA kernel asset initialization failed and the selected Chrome session was not attachable through the browser CLI. See `PHASE_13_QA_REPORT.md`, `PHASE_14_UX_AUDIT.md`, and `PHASE_15_SUBMISSION_READINESS.md`. Release remains NO-GO.

Phase 8A semantic mapping was added as an explicit, server-side Responses API action. It accepts only strict structured candidates that reference existing buyer line codes, labels model confidence as uncalibrated, retains the deterministic mapping path, and never records a buyer confirmation. Isolated mock tests passed; no real OpenAI call was performed. Phase 8C term decisions append accept/reject/defer dispositions with checked-evidence and applicability gates. A typed, buyer-selected operation applies only a checked, unconditional line percentage discount after exact source matching; conditional/compound discounts, freight, taxes and other accepted terms remain outside normalization.

### Phase 11 warehouse quantity reconciliation follow-up — December 3, 2026

Award proposals consume published RFx quantity-basis allocations and distribute each awarded SKU quantity across the listed warehouses. Those percentages are pinned in immutable comparison snapshots (`comparison-1.5`) so stale-snapshot checks protect the exact location basis. Whole-carton quantities use the existing deterministic largest-remainder rule; decimal quantities receive an explicit residual correction so site quantities sum exactly to the requested line quantity. Buyers can review source-backed supplier coverage per RFx warehouse; a geographic strategy selects the lowest eligible supplier per SKU/site only when coverage is confirmed. Missing or ambiguous coverage and site MOQ shortfalls block complete approval. Per-site quantities and awards persist in their own additive tables.

### Phase 11 supplier coverage review and geographic award — December 3, 2026

Coverage decisions are append-only and tied to the active submission and source run. Accepting covered/not-covered requires checked `commercial_terms.delivery_locations` wording that names the RFx site and is locally consistent with the chosen outcome. Missing, deferred, conflicting, or ambiguous values remain review-required. Comparison snapshots pin the decision, source wording and lineage. The geographic award strategy can select different eligible suppliers for each SKU/site, applies accepted MOQ against site quantity, and stores each SKU/vendor/site allocation. Suppliers are not ranked for a site without buyer-confirmed coverage.

Focused coverage/comparison/award tests: **13 passed**. Latest full backend suite after per-unit freight and legacy snapshot compatibility: **197 passed**, one existing Starlette/httpx warning (132.87 seconds). Frontend build passed with 1,610 modules (371.81 kB JS, gzip 107.27 kB). Browser UAT and live-provider checks remain outstanding; overall release remains NO-GO.

Focused award tests: **8 passed**, one existing Starlette/httpx warning. The full suite and frontend build after this slice are pending.

### Phase 8/9 source-backed per-unit line freight — December 3, 2026

Buyers may apply an exact line freight observation only when evidence is checked, the term is accepted as line-scoped, a single amount/currency/per-unit basis appears in source wording, and the amount currency and UOM match the source quote and buyer-confirmed SKU. It is stored as a separate append-only application. Normalization uses the existing explicit FX assumption and displays a separate pre-tax landed rate; the material-only comparison rate stays unchanged. Taxes, fixed or location/vendor freight remain excluded. Award optimization does not yet consume the freight-inclusive amount.

Verification: focused normalization, commercial-term, and comparison regression passed **25 tests** (14.94 seconds, one existing warning); full backend passed **197 tests** (132.87 seconds, one existing warning); TypeScript/Vite build passed with 1,610 modules (371.81 kB JS, gzip 107.27 kB). CUA could not initialize and elevated agent-browser auto-connect found no Chrome DevTools endpoint, so Phase 14 browser verification remains unexecuted.

### Phase 8 procurement eligibility follow-up — December 3, 2026

Supplier MOQ observations can now be applied as a source-backed line constraint only after checked evidence, buyer confirmation of the SKU mapping, a single explicit quantity and unit, and exact unit agreement with the RFx line. MOQ acceptance is persisted separately from price normalization and remains append-only through the linked term decision. Comparison retains the raw/normalized quote price for review but marks unresolved MOQ, missing requested quantity, or MOQ above requested quantity as ineligible; eligible quantities at or below the request remain eligible. MOQ and review status are included in comparison snapshots, UI, CSV and the comparison calculation version (`comparison-1.2`). Unknown MOQ is never treated as zero.

**Verification:** the focused commercial-term, comparison, comparison API and award suites passed **15 tests**, with one existing Starlette/httpx warning (the comparison API and term API regression subset with the added persistence case passed 8 tests). Award warehouse-split tests passed **8 tests**. After pinning location percentages into comparison data, the latest full backend suite passed **187 tests** in 134.27 seconds with the same warning. The frontend TypeScript check and Vite production build passed (1,609 modules; latest JS bundle 365.93 kB, gzip 106.15 kB). These are automated results; no live supplier response or browser UAT was run for this slice. This does not close Phase 7 live-provider evidence or Phase 14 browser attachment, and the overall release remains NO-GO.

### RFx co-pilot OpenAI 429 recovery messaging — December 3, 2026

The reported `AI service could not complete this turn` was traced to `RateLimitError` entries in the isolated 8002 backend log; it is an upstream Responses API failure, not an RFx schema or database rejection. The co-pilot now distinguishes an explicit OpenAI insufficient-quota/billing code from ordinary request throttling, tells the buyer what to check, and preserves the existing saved-message retry flow. The provider response code for the reported live turns was not logged, so the exact quota-versus-throttle cause remains unverified. Two focused mocked tests passed (quota messaging and saved-message retry); no live API call was made. See [provider limit guidance](EDGE_CASES.md#8-openai-provider-rate-limits-and-quota).
# Distribution simulation availability — December 3, 2026

The supplier-response simulator remains available for published RFxs after all five fictional supplier invitations are recorded, including RFxs whose requirements differ from the original demo fixture. The distribution workspace displays a warning in that case that the response documents are synthetic and may not match the event; the warning does not represent actual supplier offers. Individual simulation remains available for each dispatched fictional supplier. No response was simulated as part of this code change.
