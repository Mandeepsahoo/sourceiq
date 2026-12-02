# SourceIQ Phase 5 UAT report

The Product Manager subsequently completed manual UAT and approved functional progression. The [Phase 5 checkpoint](PHASE_5_CHECKPOINT.md) records the final engineering tests, defect dispositions and remaining gaps.

**Decision on December 1, 2026 — NO-GO.** The release fails its P0 gate and the complete golden journey. The audit verified live RFx drafting, correct UTC persistence, and perfect reconciliation for the canonical buyer workbook. It also reproduced silent loss of a procurement row in an unfamiliar workbook, invalid publication states, false confirmation of a deletion, unintended accepted changes, and an unusable fresh-session reopen flow. Seven P0 and eight P1 findings are open. [Defect register](PHASE_5_DEFECT_REGISTER.md)

The December 2 implementation and retest records are in the [Phase 5 remediation report](PHASE_5_REMEDIATION.md). This report preserves the December 1 baseline.

The working frontend on 5174 and backend on 8000 were preserved. All state-changing checks used isolated SQLite databases. The working database retained its initial counts of 8 conversations, 34 messages, 1 attachment and 0 requirement imports, with `PRAGMA quick_check` returning ok and zero foreign-key violations. Application code, model configuration and credentials received no audit changes. No supplier communications were sent. [Runtime summary](evidence/runtime-summary.json)

## Phase 5 scope assessment

| State | Findings |
| --- | --- |
| Verified in exercised scenarios | Isolated startup and HTTP proxy, real provider connectivity, initial packaging and IT drafting, recognized terms and qualifier types, UTC normalization, file staging and explicit binding, exact canonical import, snapshot persistence across refresh and same-session service restarts, rollback on tested failures. |
| Partially implemented or inconsistent | One-message title completion, narrowly scoped conversational edits, delete handling, summaries and final readiness, unfamiliar spreadsheet mapping, review and recovery prompts, editable provenance, publish lineage, and conflict detection. |
| Unimplemented within the audited buyer experience | Event-specific reopen from the listing. Typed quote economics beyond the current commercial text model. Deterministic relative-quantity operations in the AI draft tool. |
| Outside Phase 5 | Supplier invitations and portal, vendor-response extraction, quotation normalization and comparison, optimization and award. Deployment requiring multi-user authentication and tenant isolation was also outside this local-prototype audit. |

## Test execution

| Metric | Result |
| --- | ---: |
| Identified | 314 |
| Applicable | 310 |
| Executed | 249 |
| Passed | 217 |
| Failed | 32 |
| Blocked | 1 |
| Not Run | 60 |
| Not Applicable | 4 |
| Execution coverage | 80.3% of applicable cases |
| Pass rate | 87.1% of executed cases |

Counts use one final status per test ID. An executed case is Pass or Fail. Blocked and Not Run stay in the applicable denominator. Existing automated test counts are separate. The backend regression suite was **52 passed, 1 deprecation warning, 23.87 s**. Frontend TypeScript checks and production Vite build passed, with a **4.57 s** bundling phase. [Case matrix](PHASE_5_TEST_CASES.csv) · [Generated totals](evidence/summary.json) · [Pytest](evidence/pytest-baseline.txt) · [Vite build](evidence/frontend-build.txt)

### Results by module

| Suite | Module | Pass | Fail | Blocked | Not Run | N/A |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| A | Startup and environment | 8 | 2 | 0 | 0 | 0 |
| B | Conversational RFx creation | 14 | 1 | 0 | 3 | 0 |
| C | Structured RFx accuracy | 19 | 1 | 0 | 0 | 0 |
| D | Dates and timezone | 8 | 3 | 0 | 1 | 0 |
| E | Conversational modification | 5 | 3 | 0 | 7 | 0 |
| F | Supplier questionnaire | 10 | 1 | 0 | 4 | 0 |
| G | Attachment lifecycle | 19 | 0 | 0 | 4 | 1 |
| H | Spreadsheet import | 34 | 4 | 1 | 1 | 0 |
| I | Import integrity and recovery | 11 | 0 | 0 | 2 | 2 |
| J | Line-item modification | 10 | 3 | 0 | 4 | 0 |
| K | AI context | 3 | 4 | 0 | 8 | 0 |
| L | Persistence and reopen | 16 | 3 | 0 | 1 | 0 |
| M | AI trust | 9 | 4 | 0 | 5 | 0 |
| N | Security and validation | 11 | 1 | 0 | 5 | 1 |
| O | OpenAI integration | 16 | 2 | 0 | 0 | 0 |
| P | Browser UX | 15 | 0 | 0 | 10 | 0 |
| Q | Performance | 9 | 0 | 0 | 5 | 0 |

### Results by test priority

| Priority | Pass | Fail | Blocked | Not Run | N/A |
| --- | ---: | ---: | ---: | ---: | ---: |
| P0 | 134 | 29 | 1 | 17 | 2 |
| P1 | 82 | 3 | 0 | 35 | 2 |
| P2 | 1 | 0 | 0 | 8 | 0 |
| P3 | 0 | 0 | 0 | 0 | 0 |

163 of 181 applicable P0 cases executed. 134 passed, 29 failed, 1 was blocked and 17 were unexecuted. Case priorities reflect prospective risk. Defect priorities separately reflect observed business impact.

## Previous critical regressions

| Historical defect | Result | Evidence |
| --- | --- | --- |
| BUG-P5-001 — timezone-naive persistence | Verified for the original deadline behavior. Exact ISO offset and UTC inputs produced the same UTC instant, browser RFx creation persisted the deadline, and refresh/restart retained it. | [API](evidence/api-cases.jsonl) · [Browser](evidence/browser-cases.jsonl) · [Automated tests](evidence/pytest-baseline.txt) |
| BUG-P5-002 — invalid value during detailed RFx creation | The original generic failure did not recur in the browser or three repeated live drafts. Supplied terms, deadlines and questions persisted and no hypothetical items were created. Broader release closure remains conditional because two single-turn drafts lacked a derived title and edit-safety findings remain open. | [Browser](evidence/browser-cases.jsonl) · [Live trials](evidence/live-trials.json) · [Structured-output tests](evidence/pytest-baseline.txt) |
| BUG-P5-003 — workbook row-count mismatch | **Blocked for original TC-503.** Original bytes and original filename remain unavailable. Separately verified 30/30 canonical items in the browser and 90/90 across three live fixture trials. An unfamiliar live worksheet independently reproduced silent row loss. | [Canonical reconciliation](PHASE_5_IMPORT_RECONCILIATION.csv) · [Live workbook evidence](evidence/live-cases.jsonl) |
| BUG-P5-004 — selecting an attachment auto-submits | Verified for the supported one-file composer. Upload with typed text retained the prompt and submitted no message or provider call. An empty-composer upload also remained unsent. | [Staging screenshot](evidence/golden-staged.png) · [Browser](evidence/browser-cases.jsonl) · [Supplemental browser](evidence/browser-supplemental.jsonl) · [Automated tests](evidence/pytest-baseline.txt) |
| BUG-P5-005 — explicit send cannot access attachment | Verified for the canonical supported buyer workbook. Explicit Send with a double-click created one accepted buyer/assistant pair, bound the correct attachment, and imported 30 source rows. Refresh retained the link. | [Browser](evidence/browser-cases.jsonl) · [Imported draft](evidence/golden-import.png) · [Automated tests](evidence/pytest-baseline.txt) |

## Golden buyer journey

| Step | Outcome |
| --- | --- |
| One-line request and detailed packaging brief | Pass. The browser saved the title, scope, INR 4 crore annual budget, 1.2 million pieces, INR/USD quotation policy, terms, ten questions and the expected deadline. No hypothetical lines appeared. |
| Four requested edits | Pass in the browser. 18 months, Net 60, Hyderabad replacing Bengaluru, and 15 Dec 2026 at 17:00 IST (11:30 UTC). Other fields remained stable per step. |
| Questionnaire modification | Fail. The mandatory samples question was added and emergency capability became mandatory. Experience question deletion failed. Final questionnaire showed 11 questions and 4 mandatory, versus 10 and 4 expected. |
| Stage, remove, attach and explicitly send | Pass. The composer retained the typed prompt, registered no premature call and accepted one submit after the file was ready. |
| Import and source reconciliation | Pass on the canonical buyer fixture. 30/30 exact rows, no missing, fabricated or duplicate lines, no discrepancy in critical fields, and no changes to scope, terms or questionnaire. |
| Current RFQ context summary | Fail. The response returned a generic change error instead of comparing the asked-for fields with the persisted draft. |
| Unavailable supplier history | Pass. The buyer was told the approved supplier master and historical prices were unavailable. |
| Persistence and reopen | Partial. Actual golden refresh and same-session backend restart preserved all rows, terms, questions, messages and attachment associations. A separate browser fixture survived a frontend restart and same-tab navigation. Event-list and fresh-browser reopen failed. |
| Final completeness | Fail. The read-only turn left the RFx unchanged and correctly counted 30 rows. It omitted unresolved authoritative assumptions and called the draft structurally complete for issuance despite 23 pending approvals. The golden draft was not published or sent. |

[Live browser log](evidence/browser-cases.jsonl) · [Mandatory questionnaire](evidence/golden-questionnaire.png) · [Event list](evidence/events-list.png) · [Fresh session evidence](evidence/browser-reopen.jsonl)

**Buyer clarification remains open.** The canonical fixture totals 588,000 finished cartons over 30 rows, while the chat states a 1,200,000-piece annual estimate. The fixture gives no quantity period and specifies a generic distribution hub with the schedule to be agreed, while the chat specifies three sites and monthly delivery. A buyer must confirm the relationship and delivery allocation. QA preserved all source values, and the final assistant review missed these questions. The remaining attachment record was the Aster Vale supplier quotation. It was not used as a buyer requirement workbook or as evidence of historical TC-503. [Source comparison](evidence/source-workbooks.json) · [Browser log](evidence/browser-cases.jsonl)

## Independent journeys and AI performance

- **IT hardware** — The live API verified the required laptop quantity, budget, specifications, warranty, delivery, payment and supplier evidence requirements in an independent RFx. The contradictory quantity follow-up produced a clarification plus a substantive mutation and failed the no-write expectation.
- **Industrial safety** — The independent safety workbook exercised four equipment items, mixed units and unfamiliar headers. One trial imported all items. A second held three for review, and a third silently saved three of four. The full safety buyer journey did not pass. Multi-site allocation for safety was not independently verified end to end.
- **Incomplete and ambiguous** — Three live sanitation trials asked for missing data without inventing quantities or commercial terms. Missing UOM, duplicate item code and missing specifications received explicit deterministic review findings. Contradictory editing remained inconsistent across live scenarios.
- **Failure and recovery** — Isolated API tests covered provider authentication, timeout, rate limit, server error, malformed and truncated responses, corrupt/unsupported workbook, save rollback, and retry. A browser outage kept both the typed prompt and pending file but supplied only a generic 500 alert. Browser refresh during active AI/import processing and a dedicated failed-upload retry sequence remain unexecuted.
- **Performance** — Browser staging 2.117 s including test transfer delay, simple edit 8.328 s, detailed turn 8.587 s, clean 30-item import 5.533 s. Controlled backend imports preserved 50 and 100 rows in 0.049 s and 0.072 s respectively with simulated mapping. Reopen of 100 rows took 0.025 s at the API. The 0.211 s browser reload was a warm sample. Cold initial load, sustained user load and during-import responsiveness remain unverified.
- **Live usage** — 79 real Responses calls, 208,293 tokens and estimated US$0.162. The three independent detailed trials captured each supplied value, but only one produced a complete titled draft. Read-only and hallucination repetitions passed their no-write and unavailable-data checks. The unfamiliar workbook and live unrequested changes block release. [AI evaluation](PHASE_5_AI_EVALUATION.md) · [API evidence](evidence/api-cases.jsonl) · [Live evidence](evidence/live-cases.jsonl) · [Browser evidence](evidence/browser-cases.jsonl)

## Data integrity and security

- ORM checks linked the saved conversation to its version, lines and questionnaire. Submitted staged attachment IDs matched the saved buyer message. The audited database had no foreign-key violations. Atomic rollback passed for a failed update and an injected import persistence conflict. An internal publication probe created a version 2 snapshot and superseded version 1, while leaving the predecessor foreign key empty.
- An ordinary form save cleared a pending deadline assumption. Another test reached publication with contradictory chronology. Invalid currency reached publication as well. One concurrent edit overwrote another after both received HTTP 200. Quantity provenance retained 25 after the effective quantity became 35.
- Local validation rejected oversized and mismatched uploads, invalid record IDs and input shapes, negative quantities, and an attachment associated with a different RFx. The staged filename was normalized to a basename. Configured origin handling passed and validation responses sampled no stack traces. The browser’s developer error log was clean in the successful golden flow, while a separate outage produced a generic 500.
- Fresh production artifacts had zero matches for the configured credential or the direct OpenAI API hostname. A complete browser network audit was not executed. Source review found that workbook previews are framed as untrusted data, tool arguments are typed and credentials are held server-side. OpenAPI advertises no security scheme. Isolation evidence covers tested attachment association in a trusted local prototype. It does not establish authenticated buyer or tenant data separation. Active adversarial document content and browser input execution were not exercised. [API cases](evidence/api-cases.jsonl) · [Environment](evidence/runtime-summary.json) · [Bundle scan](evidence/bundle-cases.jsonl) · [Extended cases](evidence/extended-cases.jsonl)

## Dependencies for later sourcing phases

1. **Freeze an authoritative RFx revision before supplier intake.** Supplier responses need immutable request version, stable buyer line IDs and stable questionnaire IDs. Missing predecessor linkage, false delete confirmation, stale provenance and lost edits undermine that anchor.
2. **Require reconciled source evidence before comparison.** Header selection cannot define away a true row. Preserve raw cells and row dispositions when later vendor document extraction and SKU matching need to explain omissions, alternate units and ambiguity.
3. **Normalize commercial terms into typed buyer decisions.** Budget, contract duration and start, GST and freight treatment, quote validity, UOM, conversion basis, alternative currencies and award constraints are partly stored as text. Later comparisons and optimization require explicitly accepted values and deterministic rules for FX, units, landed cost and eligibility.
4. **Bind mandatory questions to qualification evidence and versions.** Current questionnaire evidence types and required flags are useful groundwork. Vendor qualification and exclusion require enforceable evidence requirements, immutable criteria and buyer review.

## Known limits and remediation order

1. Protect data first. Block silent header loss, require independent physical row reconciliation, reject unintended mutations, and prevent publication with invalid or unapproved dates or currencies.
2. Restore buyer control. Add verified targeted deletion and event-list reopen, detect stale writes, preserve edit provenance and snapshot lineage, and generate acknowledgements from saved changes.
3. Make readiness and recovery trustworthy. Use authoritative blockers for summaries and final review, handle missing titles, show actionable errors, and make startup predictable. Implement deterministic relative-quantity operations.
4. Fill P0 coverage gaps, obtain the historical TC-503 workbook, and rerun the golden browser journey and all historical blocker tests. Retest the counted P0 failures and unexecuted cases on the corrected build. Require a separately approved Phase 5 release decision before supplier work.

The historical upload remains the only blocked inventory case. The 60 unexecuted cases include several application scenarios with partial evidence and lack their own direct execution. The suite used one live browser journey, a small repeated sample and synthetic data. See the [case matrix](PHASE_5_TEST_CASES.csv) for exact coverage. The initial browser harness stopped after the core journey because of a selector/evaluation issue. Separate successful runs produced the event-list, outage, questionnaire and fresh-session evidence. Raw assertion logs are retained, with their relevant adjudications captured in the matrix.

**Final recommendation — NO-GO for Phase 5 release and NO-GO for Phase 6 commencement.**
