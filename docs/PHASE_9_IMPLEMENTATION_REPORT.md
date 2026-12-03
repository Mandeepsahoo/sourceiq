# Phase 9 — Comparative Statement

**Status:** Comparison API, immutable snapshot, CSV export, and review screen are implemented in the working tree; integration is in progress.

## Delivered

- Version-scoped comparison uses the latest supplier submission revision and latest extraction run per submitted source.
- Each supplier/SKU cell distinguishes ready, blocked, needs review, multiple sources, not quoted, and not assessed. Missing prices remain null.
- Only buyer-confirmed mapping and current normalization snapshots produce a comparable unit rate. A mapping or correction change makes its prior normalized result stale until recalculated.
- Qualification state is shown per supplier; pending/failed vendors are excluded from award-eligible offers. A ready price can remain visible while eligibility is false.
- Estimated line values use the published RFx quantity and are labeled estimates. Partial known amounts are null when no value is known; complete totals require complete ready coverage and qualification eligibility.
- Snapshots are fingerprinted, persisted, idempotent for unchanged inputs, and carry source-run, normalization, and qualification snapshot references.
- CSV export is generated from the same persisted comparison snapshot displayed by the UI.
- The comparative workspace includes response/qualification status, line-level source prices, blockers, excluded terms, lineage IDs, and links back to supplier response evidence.
- The snapshot/CSV/workspace expose the gross normalized rate and the amount/percentage of any explicitly accepted, supported line discount alongside the net rate. They also expose an accepted MOQ or its unresolved status; MOQ is an eligibility gate, not a price adjustment. Exact, checked per-unit line freight may be applied only after source currency and buyer-confirmed SKU unit validation; it is displayed separately as a pre-tax landed rate. Taxes and fixed/vendor-level freight remain excluded. Published RFx warehouse percentages and source-reviewed supplier coverage are pinned into comparison snapshots (`comparison-1.5`) so geographic awards derive from the same immutable basis.

## Files

- Backend: `app/comparison.py`, `app/comparison_api.py`, `app/models.py`, `app/main.py`.
- Tests: `tests/test_comparison.py`, `tests/test_comparison_api.py`.
- Frontend: `src/components/comparison-workspace.tsx`, `src/pages/rfx-distribution-page.tsx`, `src/lib/distribution-api.ts`.
- Documentation: `docs/DATA_MODEL.md`, `docs/BUILD_PLAN.md`, execution tracker.

## Verification

- Focused Phase 9 tests: **5 passed**, one existing Starlette/httpx warning.
- Frontend TypeScript/Vite build: **passed** (Vite 6.4.6; 1,607 modules).
- Complete backend suite after this Phase 9 increment: **163 passed**, one existing Starlette/httpx deprecation warning (60.54 seconds).
- Latest complete backend regression after source-reviewed coverage, geographic awards, exact line-freight support, and legacy snapshot compatibility: **197 passed**, one existing warning (132.87 seconds). Latest frontend production build passed with 1,610 modules (371.81 kB JS; gzip 107.27 kB).
- API tests cover snapshot scope/idempotency, export from the stored snapshot, response-less suppliers, no-zero behavior, buyer-confirmed normalization, qualification gating, and stale results after a correction.
- No browser UAT with populated supplier inbox is available; live OpenAI credit remains unavailable. The app server must reload to expose the new comparison endpoint.

## Limitations

- Only checked, unconditional line percentage discounts with exact source matching can affect material net rates. Exact source-backed per-unit line freight is exposed separately in the pre-tax landed rate; fixed, location, vendor-level or ambiguous freight remains excluded. Conditional/compound/group/quotation discounts and taxes remain excluded or review-required. MOQ is explicitly surfaced and gates award eligibility when unresolved or above requested quantity.
- A technical mismatch or ambiguous supplier line remains unresolved; the comparison does not choose a candidate.
- Source evidence navigation is via the supplier response detail page; the comparison cell stores lineage IDs rather than duplicating evidence content.
- Filtering is limited to qualification-eligible suppliers. Advanced sorting, coverage filters, charting, and multiple commercial-basis views remain incomplete.
