# SourceIQ Product and Technical Decisions

**Updated:** 2026-12-03  
**Purpose:** Record decisions, rationale, trade-offs and current limits. Assignment requirements remain authoritative; this log records implementation choices and does not change the original brief.

## Decision log

| ID | Date | Decision | Rationale and trade-off | Status |
|---|---|---|---|---|
| D-001 | 2026-12-03 | Preserve the existing React, TypeScript, Vite, FastAPI, SQLModel, SQLite and Pydantic architecture. | It is already implemented and supports the local prototype. Avoids an unnecessary infrastructure rewrite; SQLite/local file storage is not a production multi-user architecture. | Active |
| D-002 | 2026-12-03 | Keep AI interpretation separate from deterministic business rules and calculations. | The model can interpret unstructured text and choose typed read-only analyst tools. Python services validate and calculate normalization, comparison and award proposals. This improves auditability but requires explicit schemas and review states. | Active |
| D-003 | 2026-12-03 | Require real server-side OpenAI Responses API calls for runtime RFx drafting, document interpretation and analyst reasoning; test doubles are isolated to automated tests. | The assignment prohibits canned runtime answers. Provider failures must remain explicit and retryable. Live access has been rate-limited/credit-blocked in recorded evaluations, so real integration is present but current live availability is not verified. | Active; provider readiness open |
| D-004 | 2026-12-03 | Treat supplier documents as untrusted source data, never instructions. Preserve originals, raw extracted values, evidence, revisions and buyer decisions. | Prevents prompt injection and silent loss of provenance. Adds storage and review workflow complexity; source evidence can still be incomplete or difficult to validate. | Active |
| D-005 | 2026-12-03 | Use clearly labeled synthetic supplier identities and response fixtures; keep independent ground-truth records out of runtime extraction. | Enables repeatable testing while preventing fixture answers from masquerading as AI output. Synthetic response distribution is not real email delivery or supplier activity. | Active |
| D-006 | 2026-12-03 | Use a buyer-reviewed canonical mapping and explicit conversion basis before normalizing a quotation. Missing prices, FX, UOM factors, weights, terms or evidence remain unresolved rather than becoming zero or an assumption. | Protects comparison integrity. Some offers remain non-comparable until buyers resolve missing inputs; this is preferable to false precision. | Active |
| D-007 | 2026-12-03 | Pin analyst turns and award proposals to a persisted comparison snapshot; keep analyst tools scoped, typed and read-only. | Gives answers a reproducible data basis and prevents model-generated unrestricted database access. The current app is still unauthenticated, so this is not a tenant security boundary. | Active; security limitation open |
| D-008 | 2026-12-03 | Award outputs are advisory proposals. A buyer must review blockers and explicitly approve; approval does not dispatch an award to a supplier. | Preserves human accountability and avoids implying external execution that is not implemented. | Active |
| D-009 | 2026-12-03 | Keep distribution simulated for the prototype; clearly label invitations and fixture responses as simulated. | Avoids dependence on SMTP/vendor connectivity while preserving a demo workflow. It does not satisfy real supplier communication or prove real response ingestion at scale. | Active |
| D-010 | 2026-12-03 | Use the isolated PM walkthrough database and separate supplier object directory for demonstrations; do not reset, reseed or publish against the Golden RFQ or a user's working database. | Prevents demo setup from destroying accepted buyer data. The demo seed is synthetic, pre-response fixture-compatible data and is not the Golden RFQ. | Active |
| D-011 | 2026-12-03 | For the current session, run the isolated demo on frontend port 5177 and backend port 8003. | Existing listeners occupied ports 5176 and 8002 and could not safely be replaced in this environment. A local Vite override routes `/api` to 8003. The verified instance returned HTTP 200 for page, health and event requests. These are operational ports, not a permanent product architecture change. | Session-local |
| D-012 | 2026-12-03 | Keep unsupported or incomplete commercial calculations visible and excluded/blocking rather than claiming a complete landed-cost result. | Taxes, fixed/location freight, broad conditional discounts and advanced capacity constraints are not fully integrated. This limits award claims but avoids unsupported financial conclusions. | Active; product gap |
| D-013 | 2026-12-03 | Do not mark phases complete based on implementation reports alone; require live/provider, evidence and browser acceptance where the phase calls for it. | The worktree contains features whose runtime and UX acceptance remain open. Honest release status is **NO-GO** until required evidence is collected. | Active |

## Architecture snapshot

```text
React / TypeScript / Vite
        │ typed HTTP API
        ▼
FastAPI / Pydantic / SQLModel
   ├── SQLite relational persistence
   ├── Local original-file storage
   ├── Format parsers and evidence capture
   ├── Server-side OpenAI Responses API
   └── Deterministic review, comparison and award services
```

Detailed component and data-flow descriptions are in [ARCHITECTURE.md](ARCHITECTURE.md), [DATA_MODEL.md](DATA_MODEL.md) and [AI_WORKFLOWS.md](AI_WORKFLOWS.md). This diagram summarizes the current intended boundary; it is not a claim that every end-to-end capability has passed acceptance.

## Known trade-offs and constraints

- SQLite and local uploads are suitable for an isolated prototype, not concurrent enterprise deployment, high availability or tenant isolation.
- No production authentication/authorization model is present. Do not expose the local service to an untrusted network.
- Simulated distribution is not email delivery. Synthetic supplier documents are not evidence of actual supplier behavior.
- OpenAI quota/provider availability is external; the app must show failure and preserve retryable source state.
- Current commercial normalization is narrower than full landed-cost sourcing: taxes, fixed/location freight, broad discount allocation and advanced optimization are incomplete or excluded.
- Browser screenshots and populated-data UX acceptance remain outstanding. HTTP status checks do not prove visual or workflow correctness.
- The latest documentation has inconsistent historical result summaries (197 vs. 199 backend tests; 1,610 vs. 1,611 frontend modules). Re-run both suites on one revision before reporting a final release result.

## Change control

When a product or architecture decision changes, add a dated row with the reason and trade-off. Update [ASSIGNMENT.md](ASSIGNMENT.md) only when the product requirements themselves change; update [PROGRESS.md](PROGRESS.md) for implementation and verification status.
