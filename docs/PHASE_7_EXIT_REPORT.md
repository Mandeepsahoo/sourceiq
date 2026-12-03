# SourceIQ Phase 7 exit report

**Date:** December 3, 2026  
**Decision:** **NO-GO for Phase 7 acceptance/release.** Phase 7A–7G extraction functionality is implemented in the working tree, but the final five-supplier live replay did not complete and image/evidence review gaps remain. After this report, the buyer explicitly directed work on Phases 8–15 to proceed without waiting at release gates. That downstream work is documented separately and does not change Phase 7's acceptance status.

## 1. Scope and evidence standard

This report distinguishes code coverage, live model calls, and browser/product acceptance. Passing a mock-provider unit test does not prove live extraction accuracy. Live runs used the configured OpenAI Responses model against the repository's original fictional supplier documents, an isolated temporary SQLite database and no ground-truth input in the runtime request. Evaluation runs read the independent ground-truth file only after extraction.

The original fixture files were read only and remain unchanged. All smoke databases were temporary and disposed after the run. On a follow-up environment check on December 3, the existing frontend and backend were running: both `/api/health` endpoints returned `{"status":"ok","database":"ok"}`, and the UI showed **API connected** and 13 existing sourcing events. The supplier inbox had zero responses, so a full extraction journey could not be exercised without adding test records. No product/database data was changed during this read-only browser pass. A single bounded real API connectivity request returned HTTP 429 `credit_balance_exhausted`; the required post-retry live replay cannot run until the configured account has API credit. The prior build and backend test results remain as reported below.

## 2. Requirement status

| Requirement | Status | Evidence and limits |
|---|---|---|
| Application foundation and frontend/backend connectivity | **Verified for basic connectivity; workflow partially verified** | On follow-up, both live health routes returned database `ok`; the browser showed API connected and 13 events. The supplier inbox showed zero responses; end-to-end extraction UI flow was not available. |
| Database persistence and relationships | **Implemented and automated-test verified** | Full suite passed 134 tests. The latest isolated live job persisted 20 extraction runs and 20 source-run records before its temporary database was removed. No working database was edited. |
| Synthetic procurement dataset integrity | **Verified by tests and source preservation** | Earlier live evaluation ran against the original 30-line RFx and five supplier fixtures. Fixture hash/regeneration checks are covered by existing tests. No source fixture was edited. |
| Actual OpenAI API integration | **Previously verified; currently blocked for final replay** | Real Responses API model `gpt-5.4-mini-2026-03-17` produced structured output in prior full and targeted runs. Latest full run hit 114 rate limits and one timeout. A bounded follow-up connection request returned HTTP 429 `credit_balance_exhausted`. |
| Multi-turn RFx creation | **Automated tests verified from earlier phases** | Existing Phase 1–5 persisted-conversation tests remain in the passing full suite. No new live browser draft flow was run in this exit audit. |
| Scope, line items, questionnaire and commercial terms creation/modification | **Automated tests verified from earlier phases** | Existing conversational draft tests and Phase 5 accepted work remain in scope; no Phase 8 implementation is included. |
| Missing/ambiguous supplier information | **Partially verified** | Strict schema/evidence checks preserve nulls and surface ambiguity, invalid citations and partial extraction. Real image values remain visual-review required; some candidate fields had invalid citations. |
| RFx publication readiness and versioning | **Automated tests verified from earlier phases** | Phase 5/6 publication/version gates are unchanged; this audit did not alter the Golden RFQ. |
| Persistence across refreshes | **Automated tests verified from earlier phases** | Existing browser/API persistence regressions remain in the backend suite. No interactive browser run was possible on port 5174. |
| No hardcoded or simulated AI responses | **Verified for extraction path** | Runtime extraction makes real Responses calls; test doubles are isolated. The live scripts do not access ground truth before extraction. |
| Security and validation controls | **Partially verified** | Strict Pydantic output, allowlisted question-code mapping, file limits, immutable originals, untrusted-source prompts, evidence validation, role checks and bounded retries are covered. No authentication/tenant security boundary exists. |
| Frontend build and backend tests | **Verified with current rerun limitation** | Follow-up `npm run build` passed. Prior completed final-source `pytest backend/tests -q` reported **134 passed** with one Starlette/httpx warning. In this follow-up, the full rerun and the broader extraction test invocation remained silent beyond three minutes and were interrupted; the focused `test_multiformat_extraction.py` suite completed **13 passed**, one warning. |

## 3. Live extraction measurements

### Earlier completed five-supplier pass

The earlier real-model run persisted 20 source runs and completed processing across five suppliers. Against the independent synthetic oracle, the selected primary documents yielded **97/112 expected line candidates**, **95/97 exact raw price values (97.94%)**, and **97/97 currency and pricing-unit matches**. It extracted **75/75 dedicated questionnaire answers with exact text**. The image contributed 10 line candidates, but its prior guard removed image-only identifiers/descriptions; **197 evidence fields were unavailable**. Across primary sources there were **1,434 checked**, **197 unavailable**, and **63 invalid** evidence records. This was not a complete one-hundred-percent line recall result; Cedar email rows were omitted.

### Targeted Cedar email recovery

The original Cedar `.eml` body lists 15 explicit CTN line codes, dimensions and INR/kg prices. A targeted real-model run with bounded four-row recovery persisted four isolated source runs and produced **15/15 line candidates**, **15/15 exact raw prices**, **15/15 currencies and units**, and **15/15 exact source codes**. It also extracted 15/15 questionnaire answers from the separate questionnaire document. The email evidence review reported **140 checked and 17 invalid** citations. This targeted run was separate from the earlier full pass.

### Latest final-code five-supplier attempt

The latest attempt persisted 20 source runs, but provider rate limiting prevented a successful full replay. It recorded **114 rate-limit attempts and one timeout**. The run produced 29 line candidates (15 Cedar, 9 Juniper, 5 Northstar, no Morrowline/Aster quote rows due provider errors); 27/29 raw prices matched the expected-value multiset. It reported 280 checked, 227 unavailable and 21 invalid evidence fields. Juniper's visual source had 9/10 expected rows and 7/9 exact prices. Results are partial and cannot be represented as one completed end-to-end run.

The final code now honors provider `Retry-After` and request/token reset headers and applies bounded exponential fallback, with a regression test. The final live run occurred before that change; no post-change five-supplier call succeeded because the configured account had already returned repeated 429s. Its real-provider behavior remains unverified after the retry fix.

See [the detailed evaluation](qa/phase-7/AI_EXTRACTION_EVALUATION_REPORT.md) and the per-run JSON artifacts in `docs/qa/phase-7/`.

## 4. Implemented Phase 7 capabilities

- XLSX, PDF, DOCX, JPEG/PNG, captured email-body and bounded text extraction reuse the existing Phase 6 handoff, immutable source storage, strict `DocumentExtraction` schema, run history and inbox.
- Spreadsheet and PDF parsers preserve sheet/page/table/cell evidence. Word parsing preserves paragraph/table ordering and locations. Images go to the actual multimodal Responses API with source-region review evidence.
- Structured observations cover quotation lines, raw prices/currency/UOM, commercial terms, discounts, questionnaire answers, supporting-document claims, group pricing, historical references and amendments.
- Role-aware validation prevents certificate, capability or quotation sources from being counted as questionnaire responses. Captured email line recovery is bounded and requires same-segment source evidence for item identity and price.
- Source role and evidence status are visible in the existing Document Intelligence workspace. Original supplier documents remain downloadable; reprocessing creates run history rather than changing original bytes.
- Final schema version: `7g.1`. No separate microservice, database engine, frontend framework or port change was introduced.

## 5. Defects and release blockers

### P1 — Full live replay is blocked by exhausted API credit

The final synthetic full pass recorded 114 429 failures and one timeout. Final code honors provider backoff metadata and uses up to four bounded attempts, covered by tests. A later single connectivity request returned HTTP 429 `credit_balance_exhausted`, indicating billing credit rather than a short-lived pacing limit. A successful five-supplier replay requires the configured API account to have available credit; retries cannot resolve this account state. Until then, final-code extraction across all five suppliers is not verified.

### P1 — Visual rate-card output is incomplete and unverified

Latest vision output produced 9/10 expected rows and 7/9 exact prices. All image citations are unavailable for text verification by design and require visual buyer review. One row remains missing; the two seeded ambiguous characters require explicit review. No OCR fallback or manual value-correction/acceptance workflow is implemented.

### P1 — Invalid evidence remains in otherwise useful outputs

Prior complete and targeted runs included invalid citations (63 in the full run; 17 in targeted Cedar). Such fields are marked invalid and remain review-required. They are not accepted as checked evidence. The impacted raw observations are preserved, but this is material buyer-review work.

### P2 — Full extraction browser UAT remains incomplete

Follow-up read-only browser access verified the running page, API connection indicator, event list and supplier inbox. The inbox contained zero responses, so source-role, original document, extraction progress, retry/reprocess, evidence-preview and refresh-persistence interactions could not be tested end to end. Build success and API TestClient tests do not prove those workflows.

### P2 — Source-format limits

Standalone `.eml` remains an `other` attachment; the captured MIME-decoded email body is the extracted source. Some Word package features/nested layouts are flagged as unsupported. No OCR/deskew or independent certificate authentication exists.

## 6. Technical debt and procurement gaps

- Cross-document differences are reviewed but do not create a persisted buyer decision/accepted snapshot.
- Historical quote references remain unresolved; there is no supplier-scoped prior-source retrieval.
- No buyer correction/acceptance workflow persists accepted extraction values or reasons. All output remains a candidate observation.
- Final SKU mapping, duplicate resolution, UOM/FX normalization, landed cost, qualification decisions, coverage comparison, analyst queries, optimization and award decisions remain out of scope for Phase 7 and must not consume unaccepted observations.
- The application remains a local single-user prototype without authentication or tenant security. Supplier identity/certificate validity is not independently verified.
- DOCX nested tables and comments/footnotes/textboxes/tracked changes/embedded images are not fully extracted. Image-only values rely on manual review.
- Provider metadata records latency and usage where returned. Rate-limit reset handling now has automated tests but no post-change live evidence.

## 7. Corrective actions before Phase 7 acceptance

1. Restore API credit on the configured OpenAI account, then run the full five-supplier smoke using final code and require each supported primary document to complete with no provider failure.
2. Re-score line counts, price/currency/UOM, questionnaire answers, discount/group terms and evidence against independent truth. Investigate every missing or invalid critical field; keep visual-only evidence in the review-required category.
3. With the approved demo RFx and supplier responses available, complete browser UAT on port 5174, including original documents, source role display, visual image preview, processing progress, retry/reprocess and refresh persistence.
4. Review the Juniper image's missing row and two ambiguous values in the original image. Do not accept visual candidates as checked text evidence.
5. Re-run the full backend suite and frontend production build after any corrective edits.
6. Preserve Phase 8 as not started until Phase 7 is explicitly accepted.

## 8. Phase 7 readiness

**Implementation:** Phase 7A–7G code is present and the exit report/documentation is written.  
**Engineering tests:** Prior completed final-source backend suite: **134 passed**; follow-up frontend build passed. Current focused multi-format suite: **13 passed**. A follow-up full backend rerun was interrupted after more than three minutes with no output, so current rerun status is inconclusive.  
**Live API:** Genuine calls were previously verified. The latest follow-up returned HTTP 429 `credit_balance_exhausted`; final five-supplier replay is blocked. Retry-after fix is test-covered but not live reverified.  
**Product acceptance:** Incomplete; image values and invalid evidence require buyer review. Basic browser/API connectivity was verified; extraction journey UAT remains incomplete because no supplier responses exist in the active inbox.  
**Recommendation:** **NO-GO. Do not declare Phase 7 accepted or begin Phase 8 until actions 1–5 are completed and reviewed.**
