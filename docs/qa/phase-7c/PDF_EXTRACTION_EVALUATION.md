# Phase 7C PDF extraction evaluation

## Method

Live cases called the configured OpenAI Responses API through the existing extraction endpoint in isolated SQLite databases under ignored `backend/data/phase7c-eval-*`. Each test source and model output was persisted before evaluator code read the independent answer records. The original Morrowline PDF was not edited. Revised and independently authored cases used separate, fictional PDF bytes. Parser, evidence and API regression tests used isolated mocks and are reported separately.

For each live case, a quoted-line match requires the original supplier code and the expected raw price. Extra lines count against precision. Missing lines count against recall. Checked evidence means a field's cited excerpt and stated value passed the application's literal source check; an image-only citation cannot pass that check. Unknown fields are excluded from accuracy numerators and reported as unresolved. Timing covers the synchronous isolated API extraction call. Token usage is the sum reported by successful provider attempts; it does not include usage unavailable from failed attempts.

## Live cases

| Case | Actual quote lines / expected | Exact raw prices | Checked / total field citations | Elapsed | Outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| Unmodified Vendor B PDF, final live run | 27 / 27 | 27 / 27 | 405 / 419 | 104.77 s | Partially extracted because unsupported model facts and term conflicts require review |
| Controlled changed-price PDF | 27 / 27 | 27 / 27, including changed first price 52.73 → 91.73 | 392 / 393 | 80.61 s | All prices changed or retained according to source; partially extracted due one unresolved evidence point |
| Independently authored two-page digital quote | 2 / 2 | 2 / 2 | 25 / 25 | 12.05 s | Extracted |
| Mixed scanned price page plus digital terms page | 2 / 2 | 2 / 2 | 10 / 70 | 19.47 s | Partial, image-only fields require review |

The live Vendor B evidence includes the 3% rebate only if all 30 RFQ lines are awarded to the supplier and the buyer commits to the full annual volume. The offer quotes 27 lines, so the condition is not assumed to be met or applied. It also states that freight to the buyer hub is included, GST is extra, and artwork and first-article approval are required. Missing payment terms remain unknown. The other three buyer items are not invented.

The unmodified source SHA-256 was `b76c65084b5bdd8de12d42bc9c8efed89bd57f852fcf996bf9dc395ee96d07e8`. The last live run is stored under `backend/data/phase7c-eval-pbu0jfhq` with run ID `a8b65c84-b6a3-4362-bbdb-708a71bf562f`. Both pages were processed. It returned the 27 original supplier codes with no extra quoted rows, so observed line precision and recall were both **27/27 (100%)** on this one source. Source-table comparison found **27/27 prices**, **27/27 INR currencies**, **27/27 pricing units containing carton**, **27/27 lead times**, **27/27 annual reference quantities**, and **27/27 supplier-offered quantities left unknown**. This is a targeted fixture result, not a general accuracy estimate.

The original live run reported 31,327 input and 25,517 output tokens over five completed page groups. The changed-price run reported 31,322 input and 25,274 output tokens. The independent digital run reported 9,964 input and 2,207 output tokens; the mixed scan reported 9,828 input and 3,586 output tokens. These are API-reported successful-attempt totals only. Measured latency ranged from 12.05 seconds for the two-line independent quote to 104.77 seconds for the 27-line original. An earlier incomplete-response run consumed 469.58 seconds, including provider retry delay, and finished partial; this is a material user-experience risk.

As a separate read-only evidence check, QA opened the untouched original PDF again and verified that **all 405 fields marked checked in the saved live run had a source excerpt present on their stated page and a real parsed bounding box**. This checks occurrence and page placement; commercial applicability still needs buyer review. The 14 unverified citations were excluded from this numerator.

The final live run had 14 unsupported citations among 419. They were kept for review rather than credited as correct evidence. A deterministic replay of its saved genuine model outputs against the latest source-validation code, after additional field-level checks, produced **410 checked of 411 citations**. The one remaining unsupported fact was a proposed RFx reference not present in the PDF. That replay is an offline validation of persisted real provider output, **not another live API extraction**. The saved live run remains unchanged.

## Failure and ambiguity examples

- An initial controlled revision placed the last digit of a changed price in the neighboring PDF table cell. The model returned `91.7` from that altered visual source. QA corrected the **test PDF generation** to place `91.73` entirely within its own price cell and confirmed the parser read the same cell before rerunning. The original fixture was unchanged.
- One changed-price attempt received an incomplete provider result for a page group and yielded 19/27 lines. This exposed the need for bounded row recovery. Recovery now requests only unconfirmed priced rows in smaller groups, with a limit of eight extra groups; the failed raw attempt remains available for diagnosis.
- One original run produced 30 candidate lines from 27 source rows because three model-supplied item codes did not match the cited cells. Literal code and price checks now withhold those candidates. The next live run returned 27 source-backed lines.
- `Annual quantity` in the quotation table was initially called an offered quantity. Deterministic column-scope validation now retains it as a reference quantity and leaves supplier-offered volume unstated. This is reviewable if a supplier intended a capacity commitment.
- The mixed scan yielded raw candidates, but image-only text, bounding coordinates and exact excerpts could not be independently checked. Its field evidence remains review required. This is not credited as fully validated extraction.
- A model sometimes supplied numeric price-basis quantity `1` where the PDF only said “per finished carton.” The latest deterministic validation withholds that unstated number and leaves the original pricing-unit wording visible. The saved live result before this final guard is retained for audit; a focused test and offline replay verified the guard.
- Different model page groups rendered the same tax or production condition with punctuation differences. The job kept these as conflicting raw observations for buyer review. It does not silently merge potentially different commercial obligations.
- Source-directed instructions in a generated PDF were rejected as evidence by a mocked parser/evidence test. A live adversarial prompt-injection PDF was not run, so prompt-injection resistance remains a limited test result.

## QA and coverage

The original source parser found two pages, one 28-row table including its header, 27 genuine price rows, a page-two footnote and real table-cell bounding boxes. Tests also covered a two-page table with repeated headers and subtotal, malformed and encrypted PDFs, a scanned page, missing terms, conflicting payment observations, changed prices, an unseen quotation and a document instruction. These cases are mocked or parser-level unless listed in the live table.

The backend regression run passed **119 tests**, with **2 deselected** because the original Vendor A workbook was open in Excel. The full run had **117 passes and 2 failures** at those fixture tests: one could not read the Excel `~$` lock file, and one could not rewrite the open workbook. The application code did not change either fixture. The TypeScript and Vite frontend build passed. A browser click-through of the new page preview was not executed in this QA run; TestClient verified the PNG endpoint and the frontend compiled.

## Evidence and limitations

The source PDF's supplied name conflicts with the brief's “EcoCorr” label. The repository's original Morrowline file was evaluated by checksum and compared with its independent synthetic answer records. The PDF adapter never reads those answer records at runtime. The current sample is small and favorable to table detection, so its observed precision and recall do not estimate general supplier PDF performance. Field citations validate occurrence at a source coordinate, not buyer acceptance of commercial applicability. Visual-only fields require explicit review. Page-group failures and model omissions remain possible within bounded retries. Phase 7D needs its own source corpus and acceptance gate.
