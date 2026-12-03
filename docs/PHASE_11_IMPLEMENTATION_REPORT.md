# Phase 11 Implementation Report — Award Scenario Proposals

**Status:** Implemented in the working tree; not release accepted.  
**Date:** 2026-12-03

## Delivered

- Pure deterministic proposal service for single-supplier, lowest-eligible-per-line, and lowest-eligible-per-location strategies.
- Uses only ready offers with buyer-approved eligibility and normalized unit rates from a pinned comparison snapshot.
- Quantity and unit rate are reconciled per RFx line. Unknown quantities/prices, pending qualifications and incomplete coverage do not become zero.
- Persists AwardScenario plus per-SKU Allocation rows and audit events, with comparison snapshot/fingerprint lineage.
- Exports the persisted scenario as CSV without recalculating from live data. Export rows include scenario and snapshot IDs/fingerprint, calculation version, approval state, supplier/SKU/site quantities, rates, costs, blockers and excluded terms. Scope mismatch returns 404.
- CSV text cells are formula-injection escaped before download; source codes remain untrusted text in the export.
- Persists and displays supplier/warehouse exclusions with the evidence-backed comparison blockers, coverage outcome, MOQ outcome, or price-based rationale used for the strategy.
- Partial proposals expose blockers and have no total cost; they cannot be approved. Any comparison-excluded term blocks a complete comparable total.
- Buyer approval requires a reason, checks that the underlying current comparison fingerprint still matches the pinned snapshot, and records who/when/reason. Approval records a proposal decision only and does not execute supplier award.
- Comparison UI displays strategy, snapshot, row allocations, blockers and excluded commercial terms; buyers can download the scenario export directly from the reviewed proposal.
- If the published RFx contains delivery percentages, each proposed SKU quantity is deterministically distributed using the existing whole-unit largest-remainder rule and stored in `AllocationSiteQuantity`. Location totals sum exactly to the original SKU quantity. Before buyer review, supplier coverage is `not_assessed`; location-split proposals remain partial and approval-blocked until site capability is reviewed.
- The published allocation percentages are also pinned into comparison data (`comparison-1.5`), so award calculations and stale-snapshot checks use the same immutable basis as the displayed comparison.
- Buyers can record covered/not-covered/defer decisions for each published warehouse against checked supplier location wording. Decisions are append-only and scoped to the active submission/source run; contradictory active source documents remain review-required. Comparison snapshots pin the decision outcome and raw source wording. The geographic strategy selects qualified, normalized suppliers by SKU/site, checks accepted MOQ against each site's quantity, and persists one allocation per SKU/vendor/site. Missing coverage and site MOQ shortfalls block the affected allocations and complete approval.

## Verification

- Focused coverage, comparison and award API/service tests: **13 passed**, one existing Starlette/httpx warning.
- Latest focused freight, commercial review, normalization and comparison tests: **25 passed**, one existing Starlette/httpx warning (14.94 seconds).
- Focused award recommendation/API regression, including source exclusion rationale, snapshot-bound CSV export, and CSV formula-injection escaping: **11 passed**, one existing Starlette/httpx warning (13.90 seconds).
- Latest complete backend suite after exact line freight and award export/exclusion changes: **197 passed**, one existing Starlette/httpx warning (137.25 seconds).
- Latest frontend TypeScript/Vite production build: passed (1,610 modules; 372.95 kB JS, gzip 107.50 kB).
- Tests cover pending lowest-price exclusion and its rationale, quantity reconciliation, unknown quantity handling, partial-proposal approval block, stale snapshot block, coverage evidence/polarity review, geographic supplier selection, site MOQ, persisted proposal export, and approval/audit persistence.

## Limitations

- Award cost remains based on normalized material price; freight-inclusive display rates are not yet consumed by award selection. Tax, vendor-level/fixed freight, FX/location allocation, capacity and supplier-specific constraints beyond line MOQ remain excluded from optimization. Scenarios with excluded terms cannot be approved as complete.
- Supplier location facts still depend on the extraction model's `delivery_locations` field and require buyer review; no independent location-extraction evaluation set exists. Coverage does not establish capacity, freight basis, or time-specific delivery capability. Geographic outcomes are source reviewed; positive/negative wording checks are conservative and may defer complex wording for manual review. Capacity, split-award limits, savings baseline, OR-Tools, and final award execution are not implemented. MOQ is checked against requested/site quantity as an eligibility gate, not optimized across suppliers.
- Authentication and tenant authorization remain absent.
- Browser UAT remains pending.

## Manual check

Open a published RFx Comparison tab, build a comparison snapshot, and try each strategy. Confirm partial data shows blockers with a blank total and inspect excluded suppliers/sites plus their reasons. Export the scenario and reconcile IDs, fingerprint, exclusions, rates, quantities and site splits to the displayed proposal. For a complete buyer-reviewed snapshot, enter an approval reason and approve. Change source/review data after building a snapshot and verify the stale proposal is blocked with a request to rebuild. Verify approval does not send a supplier award.
