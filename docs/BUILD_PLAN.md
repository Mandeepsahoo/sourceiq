# SourceIQ Phased Build Plan

**Status:** The application foundation increment is implemented and verified as recorded below. The sourcing capabilities in Phases 1–6 remain not started.  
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
| AI extraction and reasoning | Not implemented or verified |
| Synthetic vendor fixtures | Not authored |
| Automated tests | Backend foundation API suite: 3 passed; frontend TypeScript production build passed |
| Demo, recording, and decision note | Not started |

### Application foundation increment (approved)

The user approved implementing the application foundation before the sourcing-feature phases. It supplies the frontend/backend startup path and real persistence for empty draft event records only. It does not create line items, vendors, quotations, AI extraction, comparison, or analyst behavior. Verify this increment with the backend test suite, frontend production build, and the manual API-connectivity steps in the root README.

**Verification evidence:** `npm run build` passed; `pytest tests -q` reported 3 passed (with a Starlette/httpx deprecation warning); `npm audit` reported 0 vulnerabilities; live requests to `/api/health` and `/api/events` through the Vite proxy succeeded.
