# Phase 8C — Buyer Exception Corrections

**Status:** In progress; append-only field corrections and a buyer commercial-term disposition workflow are implemented in the working tree. Exception queue and term-to-calculation integration remain incomplete.

## Delivered

- Buyers can append corrections to quoted price, currency, and pricing basis for an extracted line.
- Corrections require a nonblank value and reason; currencies must be three-letter codes.
- Each correction retains the immutable source value, preceding correction, corrected value, reason, actor, timestamp, and an `AuditEvent`.
- Corrections are scoped to the supplier submission and immutable extraction source run.
- Normalization consumes the latest buyer correction, treats it as buyer-reviewed evidence, and records the correction IDs and effective inputs in its calculation snapshot. The original extraction JSON is not changed.
- UI exposes correction entry and correction history separately from raw extracted values.

## Verification

- Focused correction/normalization API tests: **11 passed**, one existing Starlette/httpx warning.
- Phase-boundary complete backend suite: **151 passed** (85.49 seconds); latest integrated suite after MOQ eligibility/snapshot integration: **184 passed**, one existing warning (90.11 seconds).
- Frontend TypeScript/Vite production build after correction UI changes: **passed** (Vite 6.4.6; 1,605 modules).
- Tests verify append-only history, audit records, source immutability, corrected-price use in normalization, and invalid currency rejection.
- `git diff --check` is checked at the working-tree checkpoint; Git's CRLF notices are line-ending warnings.

## Remaining Phase 8C work

- A unified exception queue combining extraction issues, missing/invalid evidence, mapping ambiguity, and normalization blockers is not yet implemented.
- Corrections for taxes, freight, and lead time are not accepted into calculations. Line MOQ is accepted only as an eligibility constraint after source and confirmed-SKU-unit checks; it does not affect a normalized rate. The normalization service supports only a checked, unconditional, line-level percentage discount with an explicit buyer application; conditional, fixed-amount, group and quotation discounts remain excluded.
- A correction value is treated as buyer-reviewed only after the buyer explicitly submits it with a reason; supplier document text alone cannot create corrections.
- Populated inbox browser verification remains outstanding; current supplier inbox has no response records, and the running backend requires reload for new routes.

### Commercial-term buyer dispositions — December 3, 2026

The response workspace now lists extracted supplier-level commercial terms, discounts and line-level freight/tax/discount/conditions observations with source status. Buyers may append accept/reject/defer decisions. Accept requires a stated, non-conflicting value, checked source evidence, a non-unknown scope, explicit applicability and a reason. Original extraction JSON remains unchanged; every action is audited. Focused API tests verify evidence rejection, accepted term history and required scope/applicability.

Most dispositions still record buyer review without changing calculations. A typed application exists for simple unconditional line-level percentage discounts after checked source review. Another records an exact line MOQ after evidence, confirmed mapping and RFx-unit checks. Exact per-unit line freight can now be accepted only when the source gives one amount, explicit currency and per-unit basis matching the confirmed RFx UOM. The amount is immutable and buyer-audited; normalization converts it using the same explicit FX assumption as the quote, shows it separately in a pre-tax landed rate, and preserves the material-only rate. Currency mismatch blocks the calculated result. Fixed/vendor/location freight, tax, and ambiguous freight are not allocated or calculated. Deferral/rejection creates a new snapshot without applying the term.

Focused regression verifies discount, MOQ, freight source matching, lump-sum rejection, deterministic calculation, snapshot lineage, legacy snapshot compatibility, and defer/reversal. Latest focused set passed 25 tests (14.94 seconds); latest complete suite passed 197 tests (132.87 seconds), with one existing Starlette/httpx warning. Frontend build passed with 1,610 modules. This does not establish general landed-cost support or make freight-inclusive rates eligible for award optimization.
