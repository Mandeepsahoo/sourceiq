# Phase 8A — Deterministic SKU Mapping and Buyer Review

**Status:** In progress; not accepted. This bounded increment was started under the user's explicit direction while Phase 7 remains NO-GO. It does not certify Phase 7 extraction results or make extracted values calculation-ready.

## Scope delivered

- Deterministic, evidence-gated candidate matching for extracted quote lines against RFx lines using identifiers and supported technical attributes.
- Explicit statuses for matched, review-required, ambiguous, specification-mismatch, and unmatched lines. Missing supplier quotes are represented separately and never as zero-price lines.
- Persistence keyed to immutable extraction source-run and source-line identity, with a fingerprint to detect source changes.
- Buyer confirm/reject controls. Decisions retain a reason and append an audit history; only buyer-confirmed mapping is accepted.
- Event, response, and source-run scoping on the API.
- Review UI integrated into the existing response extraction workspace.
- Separate server-side OpenAI Responses action for semantic candidate suggestions with strict structured output, restricted buyer line-code choices, untrusted supplier text handling, and explicit uncalibrated confidence labeling.
- Semantic outputs remain advisory: model candidates never update `confirmed_rfx_line_id`; existing buyer decisions are preserved, invalid codes reject the entire output, and every saved suggestion has an audit record.

## Architecture and affected files

- Backend: `app/sku_matching.py`, `app/sku_mapping_api.py`, `app/models.py`, and router registration in `app/main.py`.
- Frontend: `src/lib/distribution-api.ts`, `src/components/sku-mapping-review.tsx`, and `src/components/response-extraction.tsx`.
- Tests: `tests/test_sku_matching.py`, `tests/test_sku_mapping_api.py`.
- SQLite schema addition is additive: `quote_line_mapping` and append-only `quote_line_mapping_decision`. Existing records and source evidence are not rewritten.

## Verification performed

- Focused deterministic mapping tests: **8 passed**; focused semantic endpoint tests: **3 passed**, each with the existing warning.
- A full backend suite after semantic mapping, commercial-term review, award work and Phase 13 regression additions previously passed **177 tests** (one existing TestClient deprecation warning; 71.55 seconds).
- A fresh rerun inside the sandbox on 2026-12-03 did not reach the first test because Windows asyncio socketpair creation was blocked. Running the same local test command outside that restriction completed **177 tests** (one existing TestClient deprecation warning; 70.22 seconds).
- Frontend TypeScript/Vite production build after semantic UI: **passed** (Vite 6.4.6; 1,609 modules).
- `git diff --check`: passed; Git emitted only line-ending normalization warnings.
- API tests verify persistence, confirm/reject history, evidence gating, ambiguous/specification conflicts, and cross-RFx isolation.
- Current app health and frontend-to-backend connectivity were verified earlier. The already-running backend worker did not expose the newly added mapping routes, so restart/reload is required before manual UI verification. No supplier response records currently exist in the active response inbox; full browser mapping UAT against real extracted supplier data was not possible.

## Known limitations and open dependencies

- Semantic candidates are real-model capability in code, but the endpoint was verified only with isolated API test doubles; live OpenAI behavior is not verified in this turn. Confidence is uncalibrated and requires buyer review.
- No accepted normalized quote-line or commercial-term dataset is created in 8A.
- Current Phase 7 extraction evidence remains unresolved for an image quotation, and a bounded live OpenAI check returned HTTP 429 `credit_balance_exhausted`. Therefore Phase 7 remains NO-GO and its candidate observations must not be treated as verified truth.
- The canonical supplier-response workflow has not been exercised in a browser with populated inbox data.
- Phase 8B–8D and Phases 9–12 have separate implementation reports and remain unaccepted; see the execution tracker for current status and gaps.

## Data safety

Before the additive schema work, a SQLite online backup was created at `backend/data/backups/sourceiq-before-phase8a-20261202T193454Z.sqlite` (1,089,536 bytes). The active database was not reset and supplier source files were not modified. `backend/data/` is ignored by Git.

## Manual verification

1. Restart the backend using the existing project command; keep the frontend on port 5174.
2. Open a response with a completed extraction source run.
3. Open SKU mapping review and inspect candidate statuses and source evidence.
4. Confirm or reject a candidate with a reason, refresh, and verify the decision and history persist.
5. Reprocess a revised source and verify the new run does not overwrite the prior decision.

This manual journey is not yet verified because the active inbox has no supplier responses.

## Exit assessment

Phase 8A is an engineering slice with automated coverage, not a phase acceptance. Phase 8 completion requires upstream Phase 7 acceptance, reviewable populated supplier data, semantic matching where needed, and the remaining normalization, exceptions, and qualification increments with their own tests and evidence.
