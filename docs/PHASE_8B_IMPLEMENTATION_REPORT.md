# Phase 8B — Deterministic Quote Normalization

**Status:** Implemented in the working tree; not phase-accepted. This slice keeps all extracted values reviewable and blocks calculations whenever required evidence, mapping, currency, or unit basis is missing.

## Delivered

- Decimal-based normalization for explicit unit, per-100, per-1,000 and approved kg-to-carton pricing bases.
- FX inputs are buyer-entered target-currency-per-source-currency rates with a required as-of date and reason; no rate is fabricated.
- Normalization requires a buyer-confirmed SKU mapping, a non-negative price, checked price and currency evidence, and a supported unit basis.
- Results retain source amount/currency/basis, target unit, conversion, dated FX, gross and net pre-tax normalized rates, optional quote-quantity extension, blockers, excluded terms and calculation version.
- A simple unconditional line percentage discount is applied only after a buyer explicitly accepts it with a typed application that matches the checked source wording and the line's conditions are explicitly not stated/not applicable. Its decision ID and inputs are part of the append-only normalization fingerprint.
- Freight and taxes remain excluded. Conditional/compound, group-level and quotation-level discounts remain excluded until their conditions and allocations have deterministic support. Line MOQ is now a separate source-backed eligibility constraint rather than a normalized price component.
- Blocked and ready results are persisted as append-only, input-fingerprinted snapshots, with audit events; identical retries return the same snapshot.
- Review UI exposes raw source values, blockers, exclusions, and the calculated pre-tax rate.

## Files

- `backend/app/quote_normalization.py`
- `backend/app/quote_normalization_api.py`
- `backend/app/models.py` (`QuoteNormalizationSnapshot`)
- `backend/app/main.py`
- `backend/tests/test_quote_normalization.py`
- `backend/tests/test_sku_mapping_api.py`
- `frontend/src/lib/distribution-api.ts`
- `frontend/src/components/sku-mapping-review.tsx`
- `docs/DATA_MODEL.md`, `docs/BUILD_PLAN.md`, and execution tracker

## Verification

- Focused normalization, commercial-term and mapping tests after the line-discount increment: **16 passed**, one existing Starlette/httpx deprecation warning.
- Complete backend suite after MOQ eligibility/snapshot integration: **184 passed**, one existing Starlette/httpx TestClient deprecation warning (90.11 seconds).
- Frontend TypeScript/Vite production build after the term-review UI changes: **passed** (Vite 6.4.6; 1,609 modules).
- The API test covers blocking before buyer confirmation, subsequent calculation, persistence, and idempotent snapshot reuse.
- No populated supplier inbox was available for browser end-to-end verification. The running backend must reload to expose new routes. Live OpenAI availability remains credit-blocked; this deterministic service does not call the model.

## Limitations

- The only calculation-ready commercial adjustment is a checked, unconditional, line-level percentage discount explicitly accepted by the buyer. Freight, taxes, fixed discounts, thresholds and group/quotation allocations are not calculated. MOQ gates award eligibility but does not alter the price calculation.
- There is no dedicated UI flow yet for managing bulk FX assumptions or approving SKU conversion weights; values must already be present on the buyer RFx line or submitted with an explicit FX reason.
- Semantic SKU matching and broader exception/correction management remain for subsequent Phase 8 slices.
- Phase 7's unresolved live/image evidence does not become trusted merely because a blocked or ready normalization record exists; checked field evidence and buyer mapping are enforced per row.
