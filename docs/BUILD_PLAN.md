# SourceIQ Phased Build Plan

**Status:** The application foundation, synthetic buyer-side schema/dataset, and conversational RFx creation increment (Phase 1) are implemented and verified as recorded below. Supplier intake/extraction, comparison, and analysis remain not started.
**Goal:** Build one trustworthy vertical slice at a time; follow [PRD.md](./PRD.md) and the original [ASSIGNMENT.md](./ASSIGNMENT.md).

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

## Phase 6 — Exports, hardening, and demo readiness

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
| AI extraction and sourcing analysis | Not implemented or verified |
| Synthetic buyer-side dataset and schema | Implemented: one 30-line annual RFx, 30 historical-spend rows reconciling to INR 40,000,000.00, five fictional suppliers, 15 questions, and empty response/award tables |
| Synthetic vendor fixtures | Implemented: five quotation formats plus questionnaire and supporting documents; test-only ground truth is isolated from runtime code; repeated generation is byte-reproducible |
| Automated tests | Backend schema/dataset, conversation/tool, datetime, spreadsheet, migration, publication, and assumption tests: 31 passed; one existing Starlette/httpx deprecation warning. Frontend TypeScript production build passed |
| Demo, recording, and decision note | Not started |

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
