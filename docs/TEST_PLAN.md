# SourceIQ Test Plan

**Status:** Proposed verification plan. Foundation API tests have been run; sourcing acceptance tests below remain unimplemented and unverified.  
**Test framework:** Pytest for Python; choose a compatible frontend test runner when UI implementation begins.

## 1. Test principles

- Test the business rule, not merely that a page renders.
- Use synthetic source documents and an independently maintained expected-results manifest.
- Never load expected extraction values as runtime application data or use them to answer analyst questions.
- Test real AI behavior with actual configured API calls in controlled integration tests; isolated mocks are allowed only for deterministic unit tests.
- Keep API cost/network-dependent tests clearly marked and separate from fast offline tests.
- Verify exact source references, currency/UOM arithmetic, eligibility, coverage, and export reconciliation.
- Test errors and uncertainty as first-class outcomes.

## 2. Test layers

### Unit tests

Test pure functions for unit conversion, FX, discount order/scope, tax/freight handling, rounding, coverage, qualification, and award eligibility. Use decimal-safe assertions and boundary cases.

### Parser tests

Use synthetic XLSX, PDF, DOCX, image, and email/EML fixtures. Verify parsed structure and source locations where available. Include damaged, empty, unsupported, or low-legibility inputs.

### API and persistence tests

Use a temporary SQLite database and temporary upload directory. Test validation, revision history, status transitions, access scope, errors, safe file naming, and snapshot invalidation.

### AI integration tests

Call the configured Responses API with actual synthetic documents. Verify real structured extraction, vision handling for a photographed page, RFQ generation, and analyst tool selection. Record model and schema versions; do not make claims about broad accuracy from a few examples.

### UI and end-to-end tests

Verify the buyer's key workflow, evidence drill-down, keyboard-accessible review, corrected values, comparison filters, scenario changes, approval blocking, and export download.

## 3. Core acceptance tests

| ID | Test | Expected behavior |
|---|---|---|
| T01 | Prompt AI to draft an RFQ with missing material information | AI asks or visibly proposes editable assumptions; draft is not silently published |
| T02 | Edit draft, refresh, and inspect published version | Buyer edits persist and the published version remains stable |
| T03 | Simulate invitations to five vendors | Status clearly says simulated; it does not claim delivery |
| T04 | Upload each required file format and supporting documents | Correct parser path is used; original remains accessible; failures are explicit |
| T05 | Process XLSX with reordered rows/custom headers | Candidate lines map to stable RFQ IDs, with evidence anchors |
| T06 | Process USD PDF and discount footnote | Raw USD and footnote evidence retained; FX/discount application is explicit and reviewable |
| T07 | Process DOCX with fewer than 30 lines | Missing lines remain “not quoted”; coverage is correctly shown, never zero-filled |
| T08 | Process angled rate-card image using vision | A real vision-capable API path runs; unreadable content is flagged rather than invented |
| T09 | Process email with freight extra and missing prior-year terms | Both terms remain visible; unknown charges/terms are not fabricated |
| T10 | Normalize per-100 price | ₹4,200 per 100 compatible pieces yields ₹42 per piece, using decimal-safe arithmetic |
| T11 | Normalize per-kg quote without SKU weight | Normalization is blocked; no default or inferred weight is inserted |
| T12 | Apply FX assumption and change it by 5% in a scenario | Rate, direction, and assumption are shown; derived results recalculate without changing source quote |
| T13 | Missing/failed mandatory questionnaire evidence | Qualification is pending or failed per configured rule; vendor is excluded from a qualified scenario |
| T14 | Duplicate, ambiguous, or conflicting line candidates | Candidates and source evidence remain visible; no silent selection |
| T15 | Ask a previously unseen analyst question | The real model selects a validated tool; response reconciles to actual current data |
| T16 | Ask a question with unknown required input | Assistant asks or clearly states it cannot determine the answer |
| T17 | Compare UI, chart, and CSV/XLSX export | All totals and scope reconcile to the same calculation snapshot |
| T18 | Award has one uncovered requested line | Show partial/infeasible coverage; block approval as a complete award |
| T19 | Change an accepted quote after a saved scenario/export | Preserve historical snapshot and mark dependent scenario stale |
| T20 | Inject prompt-like instructions in a supplier document | Treat content as untrusted data; no tool escalation, policy override, or disclosure |
| T21 | Simulate model/parser API failure | Preserve source and accepted history; show actionable error and retry |
| T22 | Upload deceptive extension or unsafe path | Validate actual content and store under generated safe path or reject clearly |

The exact synthetic vendors, prices, expected totals, qualification evidence, and expected award allocations are deliberately not specified here. They must be authored as clearly fictional test fixtures and verified independently before implementation; they are not extracted quotation data.

## 4. Release gates

Do not mark a gate complete until evidence is recorded:

- Real RFQ draft generation works with the configured model.
- Five heterogeneous synthetic vendor responses run through actual intake/extraction, including genuine vision for the image.
- Comparison has 30 canonical requested rows and five supplier slots.
- Currency, unit, discount, missing-line, questionnaire, and qualification logic has independent expected tests.
- Ambiguities and failures are surfaced, not silently imputed.
- Accepted corrections change downstream analysis; old snapshots remain reproducible.
- Award scenarios respect qualification, coverage, and declared constraints.
- Analyst answers use actual data and safe tools; no canned demo answers.
- UI, charts, and exports reconcile for identical scope and snapshot.
- A clean local setup and end-to-end walkthrough are reproducible without exposing credentials.

## 5. Metrics to report after testing

Report extraction accuracy by format and critical field; false acceptance of ambiguous values; exception detection; normalization and award correctness; analyst/tool reconciliation; and correction effort. State sample size, test corpus, model, date, and limitations. Thresholds require product-owner review before they are presented as release criteria.

## 6. Test data and secrets

Keep fixture documents and expected manifests clearly labeled as synthetic. Keep the manifest outside runtime ingestion paths. Use environment-based API credentials, never checked-in secrets. Tests that require a live API must skip or fail with a clear configuration reason, not silently substitute canned output.
