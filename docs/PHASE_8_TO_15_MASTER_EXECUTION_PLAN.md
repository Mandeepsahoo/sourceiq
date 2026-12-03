# SourceIQ Phases 8–15 Master Execution Plan

**Status (December 3, 2026):** Phase 7 remains NO-GO. At the user's direction, Phases 8A–8D and 9–12 implementation have proceeded in the working tree, with unverified inputs blocked from accepted calculations. Phase 13 automation passed, while Phase 14 screenshots are blocked by the unavailable selected-browser attach and Phase 15 submission notes are drafted. No phases are release accepted; see the execution tracker and phase reports.

## Authority and scope

This plan maps the user's master execution brief to the existing SourceIQ stack and [Aerchain assignment](ASSIGNMENT.md). The assignment's end-to-end objective remains authoritative: real supplier-response interpretation, normalization, comparison, conversational analysis and evidence-backed award recommendations. The requested later phases are not permission to weaken the repository's phase exit gates. See [Phase 7 exit report](PHASE_7_EXIT_REPORT.md) and the live [execution tracker](PHASE_8_TO_15_EXECUTION_TRACKER.md).

Preserve React/TypeScript/Vite, FastAPI, SQLModel/SQLite, existing storage and OpenAI Responses integration. Reuse the published RFx, supplier submissions, immutable source documents, extraction source-run history, typed candidate observations, evidence and response-inbox UI. Do not reset the user's database, alter the Golden RFQ or original fixture files, access ground truth at runtime, or commit secrets/runtime data. No external supplier messaging or remote Git push is authorized.

## Upstream trust gate for Phase 8 integration and acceptance

Phase 7's code and automated tests are present, but acceptance remains NO-GO until all material upstream concerns are resolved and verified:

1. Run a successful final-code live extraction replay across five suppliers after provider limits permit; score against independent ground truth only after extraction.
2. Investigate missing/incorrect image quote values and invalid source evidence; ensure unresolved visual evidence remains review-required and cannot enter downstream calculations as accepted data.
3. Complete browser UAT of source roles, original-document access, processing, retries/reprocessing, evidence preview and refresh persistence on port 5174.
4. Re-run the complete backend suite and frontend production build after any fixes; document actual results.
5. Preserve Phase 7 NO-GO if material extraction/evidence defects remain. Phase 8A has been started as a bounded matching/review increment at the user's direction; do not claim integrated acceptance or use unresolved observations in downstream calculations.

The application was reachable during current verification, but the already-running backend worker did not expose the new 8A routes until reload. The active response inbox has zero response records, preventing populated browser UAT. A bounded live API call returned HTTP 429 `credit_balance_exhausted`; calls must remain stopped until provider availability changes. Do not reset or migrate the working database for convenience.

## Shared implementation architecture

The intended data pipeline is:

`Published RFx → submission revision → immutable source → extraction candidate + evidence → buyer-reviewed mapping/term/qualification decisions → versioned normalized snapshot → comparison/analysis/scenario → buyer-reviewed recommendation/export`

Keep raw extraction separate from normalized and accepted values. Use Decimal-based deterministic calculations, validated API/Pydantic contracts, scoped read-only analyst tools and persisted lineage. Each accepted correction, assumption, FX scenario or reprocess must produce traceable version/history; missing values remain unknown. UI, analyst, optimization and exports consume the same explicitly versioned dataset/calculation service.

## Phase sequence and exit gates

| Phase | Objective and vertical slice | Main reuse / likely changes | Critical exit evidence |
|---|---|---|---|
| **8 — Commercial normalization** | 8A canonical SKU matching; 8B FX/UOM/quantity/discount/freight/tax/payment normalization; 8C exception review; 8D questionnaire and qualification. | Reuse extraction observations, RFQ line/version IDs, evidence, SQLModel history and inbox. Add additive mapping/decision/normalized snapshot tables, typed matching/normalization/qualification services, review APIs and workspace. AI may suggest semantic mapping or interpret terms; deterministic code validates/calculates. | 30 canonical lines intact; all quote candidates mapped or explicitly unresolved; no fabricated offers; exact fixture-backed calculation checks; unknown freight/FX/weight/MOQ remain unresolved and block affected eligibility; qualification evidence and buyer corrections traceable. |
| **9 — Comparative statement** | Side-by-side supplier/SKU/coverage, price and landed-cost views; filters; questionnaire/qualification summaries; evidence drill-down; exports. | Consume Phase 8 accepted snapshot only. Add comparison query/service and React workspace; export from the same snapshot. | Totals reconcile to normalized rows; missing lines are not ranked as zero; exports exactly reconcile; source-to-value navigation verified. |
| **10 — Conversational procurement analyst** | Real model interprets unseen questions and invokes bounded, typed, read-only tools over the active sourcing dataset; return grounded text/tables/charts/exports. | Reuse OpenAI Responses and structured output; add tool registry, scope guards, dataset snapshot IDs, persisted conversations and UI. Never send unrestricted SQL or allow model financial arithmetic. | Live unseen and follow-up questions; tool results independently match deterministic calculations; no cross-RFx leakage, hardcoded Q&A or unsupported claims; citation and failure cases tested. |
| **11 — Award recommendation and optimization** | Single/split/qualified/location/consolidation/FX scenarios, constraints, allocation reconciliation, savings and buyer approval/export. | Use deterministic optimizer (OR-Tools only where genuinely needed), Phase 8 rules, comparison service, scenarios and explicit snapshots. | Feasible allocations reconcile by SKU/location/quantity; qualified-only scenarios exclude pending/ineligible vendors; savings use comparable basis; no autonomous award. |
| **12 — Trust, governance and auditability** | End-to-end lineage, corrections, stale-snapshot detection, confidence/uncertainty, audit history and local prototype security/observability. | Extend existing source-run history, provenance and event versioning. Add only gaps confirmed by Phase 8–11 implementation. | Corrections invalidate/recompute descendants safely; exports and UI identify dataset version; adversarial supplier instructions cannot change system behavior; permissions and limits are explicit. |
| **13 — Comprehensive QA and release hardening** | Regression, calculation, evaluation, mutation, adversarial, performance and golden journey. | Expand pytest and browser journeys using synthetic fixtures and isolated DBs. Keep independent truth QA-only. | All applicable critical tests pass; 30-SKU, five-source journey, source mutation, extraction, calculation, qualification, analyst and optimization evidence recorded; zero open critical defects. |
| **14 — UX and demonstration** | Product design audit, information architecture, review/compare/analyst/award screens, loading/error/empty states and responsive/browser checks. | Reuse existing React and shadcn patterns; changes driven by actual end-to-end gaps. | Browser-verified desktop/responsive flow, coherent states, accessible critical actions and consistent same-snapshot values. |
| **15 — Submission readiness** | Reproducible setup, demo manifest/script, decision note, architecture docs, recording storyboard and final release package. | Use verified app and synthetic dataset; no fabricated recording or impact metrics. | Fresh-start instructions verified; final tests/gates passed; real artifact paths listed; human-recorded walkthrough status disclosed. |

### Cross-phase contracts and decisions to settle in implementation

- **Matching:** deterministic exact code only when technical attributes do not conflict; semantic model suggestions stay reviewable; duplicates, extra rows, ambiguous matches and missing bids are explicit.
- **Normalization:** preserve source amount/currency/UOM/basis; version FX assumptions; KG-to-piece requires an approved SKU-specific weight; discounts/freight/tax require supported scope and applicability. MOQ remains a separate eligibility constraint: only a checked source value tied to a buyer-confirmed SKU and matching UOM can be applied. Never fan out group pricing without evidence.
- **Qualification:** rules come from the published questionnaire and approved mandatory criteria; evidence status is separate from pass/fail; missing proof is pending, not pass.
- **Dataset snapshots:** pin event/version, authoritative submission revisions, mapping decisions, accepted terms, qualification, conversion assumptions and calculation version. Staleness blocks recommendation/export or clearly labels it.
- **Analyst:** AI selects only allowlisted tools, whose outputs include scope, snapshot ID, evidence and unresolved limitations. Deterministic service owns arithmetic.
- **Optimization:** only buyer-approved constraints are hard constraints; advisory output requires review/approval; incomplete commercial data excludes affected choices or marks the scenario infeasible.

## Planning dependencies and risks

Primary dependency is Phase 7's unresolved release evidence. Further risks are no authentication/tenant boundary, local-only background jobs, imperfect visual evidence validation, no persisted accepted-extraction correction workflow, and no downstream canonical mapping/normalization tables yet. These should be addressed only at the point a phase requires them, with additive migrations and isolated backups; avoid a broad rewrite.

## Definition of done for each phase

For each phase: confirm requirements against current code; state implementation decisions and affected files; implement one integrated vertical slice; add regression tests for critical procurement rules; run actual relevant backend/frontend checks and live AI tests where applicable; perform browser UAT where the server is available; update the phase report, defect register, `docs/BUILD_PLAN.md`, and execution tracker; assess all gates. Make a local Git checkpoint only at a verified stable boundary, after reviewing status and excluding secrets, databases, original supplier documents and temporary artifacts. Never push without approval. Do not claim acceptance when a mandatory test is blocked or unexecuted.

