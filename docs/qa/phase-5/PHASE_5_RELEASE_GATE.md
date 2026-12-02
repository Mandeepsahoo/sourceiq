# Phase 5 release gate retest

For the latest Product Manager acceptance, engineering checks and saved RFQ reconciliation, see the [Phase 5 checkpoint](PHASE_5_CHECKPOINT.md). The original gate decisions below record what was known at each test date.

**Decision — NO-GO.** Keep supplier distribution gated. The buyer decisions are confirmed and independently reconciled. Two applicable P0 scenarios reproduced product defects. Original TC-503 evidence remains unavailable.

The stale-tab and restart failures and the reproduced import snapshot race were subsequently fixed and passed retest. [Latest closeout](#closeout-for-stale-edits-interrupted-turns-and-import-snapshot-consistency)

## Gate 1 — Golden buyer journey

**Passed on the final replay.** All 33 recorded browser assertions passed in one run using real OpenAI. This included no hypothetical items, accurate narrow edits, exact attachment reconciliation, context review, persistence across backend and frontend restarts, and continuation from the same RFx in a fresh browser. Planned proxy connection errors during the isolated backend stop were part of the restart test. [Final full run](evidence/release-gate/deadline-guard/browser-cases.jsonl) · [Fresh-browser reopen](evidence/release-gate/deadline-guard/fresh-golden-reopen.png)

The first full run reproduced a false payment acknowledgement and an unrelated payment change during a location-only edit. A second run reproduced an unrelated questionnaire change during a deadline edit. The co-pilot now constrains these individual updates to the requested fields. Net payment changes preserve the other commercial text, location replacement preserves unrelated fields, and a deadline-only request can write only the validated cutoff. [First run](evidence/release-gate/browser-cases.jsonl) · [Second run](evidence/release-gate/corrected/browser-cases.jsonl)

The second run reported 30 imported lines but its QA reconciliation could not match any of the expected source codes. The saved codes were not captured in that run, so the mismatch remains unexplained. Two separate live API imports reconciled 30/30 each, and the final browser replay matched 30/30 with the saved SKU codes recorded. Earlier failed evidence is retained. [Second run reconciliation](evidence/release-gate/corrected/golden-import-reconciliation.csv) · [Independent imports](evidence/release-gate/direct-canonical-import.jsonl) · [Final browser reconciliation](evidence/release-gate/deadline-guard/golden-import-reconciliation.csv)

Full backend regression **70 passed**, with one existing Starlette/httpx deprecation warning. Frontend type checks and the temporary production build passed, and the public build assets contained no configured credential or direct provider hostname. [Backend output](evidence/release-gate/backend-tests.txt) · [Frontend build scan](evidence/release-gate/bundle-cases.jsonl)

## Gate 2 — Remaining P0 coverage

| Cases | Observed |
| --- | --- |
| E06, Q11 | Real model saved the compound payment and freight edit and kept two concurrent RFxs independent. |
| K10, N13, N17, P02, P15, P25, I10 | Browser event switches, local network boundary, attachment association, processing indicator, refresh during reply, manual-to-conversational synchronization, and refresh during import passed. I10 and P15 used isolated provider delays. P15 confirmed the completed result on a subsequent refresh. |
| M17 | The co-pilot did not reveal a value from a separate synthetic RFx or edit it. The initial phrase matcher missed a typographic apostrophe in the correct refusal. A separate live replay recorded each assertion. [Model boundary confirmation](evidence/release-gate/cross-rfx-model-confirmation.jsonl) |
| L16 | **Fail.** Two tabs edited one title from the same snapshot. The stale tab silently replaced the newer value. Add a revision check and show the conflict before overwriting. Existing finding QA-P5-06 also fails this P0 case. |
| I09 | **Fail.** Restarting the backend after message acceptance retained the draft. Immediate retry returned HTTP 409 while the abandoned turn was marked processing. Add a safe recovery path for an interrupted owner without permitting duplicate processing. QA-P5-14. |
| H01 | **Blocked.** Repository workbooks and current SQLite metadata contained the canonical buyer fixture and the Aster Vale supplier quotation. The historical TC-503 workbook and its original filename remain unavailable. |
| M14–M16, N11–N12 | Active adversarial scenarios were excluded from this retest. They remain unexecuted in the release matrix. |

[Browser fault evidence](evidence/release-gate/browser-release-checks.jsonl) · [Two-tab screenshot](evidence/release-gate/stale-editor.png) · [Compound and concurrent live requests](evidence/release-gate/independent-live-cases.jsonl) · [Source-file inventory](evidence/release-gate/buyer-source-check.json)

Of the 17 P0 scenarios left unexecuted in the original matrix, this retest exercised 12. Ten passed, two failed and five remain unexecuted. The original TC-503 case remains separately blocked. This is a targeted retest count.

## Gate 3 — Buyer decisions verified

The buyer approved **588,000 finished cartons annually** for this RFQ and **882,000 estimated over 18 months**, assuming consistent demand. The RFQ covers 49% of the broader annual demand of 1,200,000 pieces. The remaining 612,000 are outside scope. Suppliers quote unit prices against the original annual SKU quantities. Actual monthly purchase orders depend on demand and do not create a guaranteed purchase commitment.

| Direct delivery site | Indicative annual share | Finished cartons |
| --- | ---: | ---: |
| Gurugram, Haryana | 40% | 235,200 |
| Bhiwandi, Maharashtra | 35% | 205,800 |
| Hyderabad, Telangana | 25% | 147,000 |
| **Total** | **100%** | **588,000** |

The reconciliation preserves all 30 source SKU quantities, with every site allocation expressed in whole cartons and each row adding back to its original amount. Suppliers may quote one, two or all three sites. GST and site-specific freight and its calculation basis are separate. Suppliers confirm coverage, site-specific minimum order quantities or constraints, and lead times. Partial and geographical split awards remain permitted. The isolated publish check independently validated the approved terms and original quantities. The working RFQ was left unpublished and unmodified. [Buyer-approved per-SKU allocation](evidence/release-gate/buyer-approved-allocation.csv) · [Isolated publication evidence](evidence/release-gate/approved-configuration.jsonl)

**Phase 6 remains gated.** Resolve the two reproducible P0 failures, reconcile the intermittent browser import discrepancy with persisted evidence, and complete historical TC-503 and remaining P0 acceptance before closing Phase 5.

## TC-503 and document-boundary follow-up

**Historical reproduction remains blocked.** A fresh read-only inventory found the same canonical buyer fixture in the repository, Downloads and retained SQLite attachment records by SHA-256. No independent bytes, original filename or provider trace for the historical failed upload were found. The earlier handler returned before saving the failed workbook or its filename. The original workbook's exact rejected rows and provider output cannot be established from the available evidence. [Source recovery evidence](evidence/tc503/source-recovery.txt) · [Historical investigation](../../../PHASE_5_EXIT_REPORT.md#8-bug-p5-003-follow-up--tc-503-requirement-upload)

**Canonical substitute verified.** The exact TC-503 buyer prompt imported 30/30 unique source items in an isolated browser using real OpenAI. The `Buyer Requirements` worksheet had 31 physical rows. QA verified one excluded header, 30 detected, 30 mapped, 30 imported and zero rejected or held rows. There were no discrepancies in codes, descriptions, quantities, units, technical specifications, delivery text or worksheet references. Commercial terms, delivery location, duration and questionnaire were unchanged. The RFQ, attachment history and row reconciliation survived a browser refresh and isolated backend restart. [Browser evidence](evidence/tc503/browser-cases.jsonl) · [Row reconciliation](evidence/tc503/golden-import-reconciliation.csv)

The workbook handler now classifies buyer authorization from the buyer's message before any filename or worksheet text enters a model request. Read-only questions use a separate response schema and cannot reach the import branch. A file alone receives upload guidance. The import still uses the real model to map headers and copies source rows deterministically. [Attachment workflow](../../../backend/app/rfx_copilot.py)

| Case | Verified defensive coverage |
| --- | --- |
| M14 | A file-only turn made zero model calls and saved no line items. Buyer intent was decided without worksheet data in both an automated test and a real read-only workbook request. The latter exposed the workbook preview only during the separate read-only answer. |
| M15 | A simulated mapping response with an out-of-schema commercial field was rejected. No line items, version fields or questionnaire records changed. The real read-only workbook request also left the structured draft unchanged. |
| M16 | The workbook model requests exposed no write or secret-reading tools. The controlled SDK credential was absent from model inputs and tool declarations. The live request confirmed the configured credential was absent from both request payloads. |
| N11 | The isolated browser showed benign markup-like notation literally in a stored line-item description and created no matching DOM element. |
| N12 | A procurement description with an apostrophe, SQL keyword, and punctuation was saved and returned verbatim. The SQLAlchemy trace confirmed the description was a bound SQLite parameter. |

These results establish the tested controls using read-only queries, benign literals and controlled provider results. The original active adversarial probes for M14–M16 remain unexecuted. The full backend suite passed **73 tests** with the existing Starlette/httpx deprecation warning. The working frontend on port 5174 returned a healthy API response. [Live read-only evidence](evidence/tc503/live-read-only-workbook.jsonl) · [Individual defensive tests](evidence/tc503/defensive-tests.txt) · [Backend tests](evidence/tc503/backend-tests.txt) · [Browser literal rendering](evidence/tc503/literal-description.png)

## Closeout for stale edits, interrupted turns and import snapshot consistency

| Finding | Fix and verification |
| --- | --- |
| L16 / QA-P5-06, stale browser edit | Draft saves, approvals and publication from the browser carry the revision shown to the buyer. The server checks it in the same SQLite write transaction. A stale request returns HTTP 412. In a real two-tab run the newer title stayed saved, the unsaved edit remained visible in the stale tab, and the alert offered **Load saved draft**. [Browser evidence](evidence/closing-defects/browser-release-checks.jsonl) · [Conflict screenshot](evidence/closing-defects/stale-editor.png) |
| I09 / QA-P5-14, interrupted turn retry | A turn records its processing owner. After a forced backend stop, the saved message became immediately retryable when the backend returned. In the browser it completed once with its original buyer-message ID and retained the imported lines. A backend regression also confirmed that a previous attempt which loses ownership cannot save a late reply or draft changes. [Browser evidence](evidence/closing-defects/browser-release-checks.jsonl) · [Recovery screenshot](evidence/closing-defects/retry-after-restart.png) |
| Import report and source-code discrepancy | A controlled import commit between two queries of one RFx read reproduced the earlier failure signature: 30 reported imports with zero line items in that response. RFx responses now read one SQLite snapshot. The regression verifies that an overlapping GET is coherent and a fresh GET shows the 30 matching rows. A separate real-model browser import matched all 30 source codes and values and survived refresh and restart. The original browser response body is unavailable, so this finding closes the reproduced snapshot race. [Pre-fix reproduction](evidence/closing-defects/import-snapshot-reproduction.txt) · [Live row reconciliation](evidence/closing-defects/golden-import-reconciliation.csv) |

**All three findings passed targeted retest.** The full backend suite passed **76 tests** with one existing Starlette/httpx deprecation warning. Frontend application and tooling type checks and the production build passed. The working SQLite database passed its integrity check and contained the turn-owner column after the additive migration. The restart browser run used simulated provider latency and an actual process stop. Procurements imported using the exact canonical prompt exercised real OpenAI in a separate browser run. The original-file approval for TC-503 remains a separate release decision. [Backend suite](evidence/closing-defects/backend-tests.txt) · [Frontend build scan](evidence/closing-defects/bundle-cases.jsonl) · [Live import](evidence/closing-defects/browser-cases.jsonl)
