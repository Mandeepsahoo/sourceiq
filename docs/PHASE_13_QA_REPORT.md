# Phase 13 QA and Release Hardening Report

**Status:** Automated regression passed; release readiness remains **NO-GO**.  
**Date:** 2026-12-03

## Verification executed

- Complete backend pytest suite after Phase 8A semantic mapping, Phase 8C term review and Phase 12/13 changes: **177 passed**, one existing Starlette/httpx TestClient deprecation warning, 71.55 seconds.
- Latest full-suite run after exact line freight and award export/exclusion changes: **197 passed**, one existing Starlette/httpx warning, 137.25 seconds. Inside the sandbox, Python 3.14's Windows asyncio `socket.socketpair()` stalled before tests; the suite completed outside that restriction.
- Latest regression after RFx co-pilot 429 guidance and analyst lineage persistence follow-up: **199 passed**, one existing Starlette/httpx warning, 151.12 seconds. The suite ran outside the Windows sandbox because local TestClient sockets stalled inside it.
- Frontend `npm run build`: passed in the latest UI state (TypeScript plus Vite, 1,610 modules; 372.95 kB JS, 107.50 kB gzip).
- Frontend production build after the follow-up changes: passed (TypeScript plus Vite, 1,610 modules; 372.95 kB JS, 107.50 kB gzip).
- Frontend build after workflow navigation wiring: passed (TypeScript plus Vite, 1,611 modules; 377.37 kB JS, 108.55 kB gzip).
- Focused analyst API suite: 4 passed, including missing OpenAI config returning 503 while preserving the question as a failed/retryable turn.
- Focused commercial-term review suite: 2 passed, covering evidence-gated accept/defer history and required scope/applicability.
- Focused normalization, commercial-term, mapping and comparison API suite after the new calculation path: **18 passed**, one existing warning.
- Focused semantic SKU suite: 3 passed with isolated mocked Responses output, invalid buyer-code rejection, and missing-provider configuration recovery. No real model call was made.
- Focused award proposal/API suite: 5 passed, covering deterministic eligibility, quantity, incomplete proposals, stale-snapshot rejection and reasoned approval.
- One Responses API contract test uses an isolated fake client. It validates the SDK call shape but is not a live-provider test.

## Release blockers and high risks

1. No live OpenAI analyst question was executed in this verification; prior Phase 7 reports document provider credit exhaustion. Actual model selection, follow-up grounding, latency and usage remain unverified.
2. No browser UAT of the comparison/analyst/award flows was completed in this QA run. The local frontend build proves compilation only.
3. The application has no authentication, authorization or tenant isolation. Event/version UUID scoping is not an access-control boundary.
4. Phase 7 overall remains NO-GO in the existing exit report; five-source live replay, image evidence disposition and supplier-response browser UAT are still outstanding.
5. Phase 8 commercial normalization supports source-matched unconditional line percentage discounts and exact per-unit line freight for separate pre-tax rate display. Source-backed MOQ gates eligibility. Taxes, fixed/location/vendor freight, freight-inclusive award optimization, conditional/group discounts and broad commercial-term corrections remain incomplete.
6. No full golden RFQ-to-five-supplier extraction, mapping, qualification, analyst and proposal journey was run against isolated data with independent truth scoring in this pass.
7. The RFx co-pilot's isolated backend log showed provider `RateLimitError` responses. The error path now explains quota vs. rate-limit conditions when the provider supplies a recognized code; the original live error body was not retained, and no live retry was made. Provider availability remains an external blocker for actual AI completion.
8. Sidebar comparison, analyst and award entries were previously disabled despite their workspace implementation. They now route through published-RFx selection. The route and TypeScript build passed, but selected-browser visual interaction remains unverified due to CUA initialization failure.

## QA conclusion

The current automated backend regression is green. That is not equivalent to the product/release acceptance criteria. Phases 8–12 remain implementation work in the working tree and are not accepted; Phase 13 cannot declare zero critical defects or release readiness while live-provider, browser, authorization and golden-journey evidence is absent.

## Frontend test limitation

`frontend/package.json` defines a production build script but no standalone frontend unit-test script. Frontend component behavior has therefore not been represented as passing automated UI tests. Browser verification is a separate pending activity.
