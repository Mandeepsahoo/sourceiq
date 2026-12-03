# Phase 7C — PDF quotation intelligence

**Scope:** Source-backed supplier PDF quotations in the existing Document Intelligence pipeline. **State:** Implemented with a partial QA gate; see the [PDF evaluation](qa/phase-7c/PDF_EXTRACTION_EVALUATION.md). Phase 7D has not started.

## What was implemented

- PyMuPDF reads up to 12 pages and 18 MiB of PDF input within the existing 10 MiB supplier upload boundary. It preserves original page order, text blocks, table cells and row relationships, actual PyMuPDF bounding boxes and page coverage. Malformed, encrypted, oversized, unreadable and truncated pages produce explicit issues. A page with insufficient machine-readable text is flagged for visual review.
- Each processed page is rendered to a bounded PNG and sent, with its cited text segments and limited issued RFx context, to the configured real OpenAI Responses model. The common strict `DocumentExtraction` schema and Phase 7A source job are reused. No supplier fixture answers enter the runtime prompt. The original PDF bytes, source checksum, model responses, attempts, result, issues, page coverage and retry lineage persist in the existing response data model.
- Table rows are processed in bounded page groups. The application checks that proposed price and supplier item codes occur in their cited cells, rejects header and total rows, deduplicates repeated observations, preserves conflicting supported observations and tries at most eight smaller recovery groups for priced rows that remain unconfirmed. A failed batch remains in the attempt history. Buyer SKU proposals without literal PDF evidence are withheld.
- Explicit currency in a PDF price-column header can supply the same line's missing model currency, with that header as evidence. An annual quantity column is preserved as reference quantity and does not establish supplier-offered capacity. Unknown prices, quantities and conditions remain unknown. No final SKU mapping, landed cost, discount application, eligibility or award decision occurs in this phase.
- Field evidence stores the immutable document ID, page, original excerpt, parsed block or table-cell ID, real bounding box where available, method and validation status. Visual-only observations remain review required, with a page reference but no claimed verified text or bounds. The response inbox shows the quoted lines, terms, issues and page coverage. The buyer navigates server-rendered page images, opens a source page, downloads the immutable PDF and can retry or reprocess.

## Product decisions and architecture

The supplied Phase 7C brief calls the Vendor B PDF “EcoCorr Packaging.” The source already in this repository is `SYN-02_morrowline_quotation.pdf` for Morrowline Corrugated. QA used the untouched repository fixture. Its 27 quoted rows and award-dependent footnote were tested against the independent synthetic answer records; no EcoCorr file was substituted or manufactured. The other three of the buyer's 30 items are not inferred from this quotation. Exact missing buyer SKU mapping remains Phase 8 work.

PDF content is untrusted. PyMuPDF parses and rasterizes without following PDF instructions, and the model receives no tools. The buyer workspace serves a PNG render for preview; the original PDF route remains a download. Visual interpretation supplies candidates only. Exact source text matching is needed for a checked citation. The common backend data snapshot supplies displayed results.

## Verification

See the [evaluation record](qa/phase-7c/PDF_EXTRACTION_EVALUATION.md) for live API cases, numeric counts, latency, usage, failures and review state. The final original-fixture live run returned **27/27 original codes and exact prices**, **27/27 INR currencies**, **27/27 carton pricing units and lead times**, and **27/27 annual quantities held as reference volume with supplier-offered quantity unknown**. The 3% full-award/full-volume condition was extracted and left unapplied. It processed both pages in 104.77 seconds and checked 405/419 candidate field citations; unsupported observations were flagged for review. A subsequent deterministic replay of saved real provider output through the latest source checks yielded 410/411 checked citations, with one unsupported proposed RFx reference. That replay was not a new live call.

Focused tests cover PDF table and page parsing, original fixture integrity, real bounding boxes, malformed and encrypted sources, image-only pages, a table continuing across pages, repeated headers and totals, unsupported citations, injected instructions, conflicts, price revisions, bounded row recovery, source download, PNG preview and persistence. Existing text and Excel extraction tests were rerun. The frontend TypeScript and Vite production build passed.

The full backend suite was attempted. Two existing demo-data fixture tests failed because a `~$SYN-01_aster_vale_quotation.xlsx` Excel lock file was present and Windows denied reading the lock file and writing the open workbook. That source was left untouched. All 119 remaining backend tests passed with one existing Starlette/httpx deprecation warning. The full-suite gate remains incomplete until the workbook is closed and those two tests are rerun.

## Manual verification

1. Open the seeded demo RFx in the frontend on port 5174. Publish with a future deadline if needed, simulate dispatch to Morrowline Corrugated and simulate its response.
2. Open that response in **Supplier responses** and select **Process document** for the PDF. Watch page-group progress and wait for completion. The existing extraction and retry buttons use the same job as Excel.
3. Review 27 extracted quotation lines, original prices and units, the annual quantity reference, page citations, the separate second-page 3% award condition and the buyer review notices. The supplier-offered quantity must remain unknown. Download the PDF and compare its first and last quoted rows with the displayed evidence.
4. Select an evidence page link and navigate between the rendered page images. Check that the source page opens without embedding the original supplier PDF. Use **Reprocess document** to create another source run; the previous attempt remains in history.
5. Upload an independent fictional scanned or revised PDF to a response revision. The scanned page should show visual review and unverified field evidence. A changed source price must appear as a changed raw price after processing.

## Limits and Phase 7D readiness

- The targeted corpus is a prototype evaluation, not production accuracy. Visual-only fields cannot acquire checked text citations without a separate independent OCR or buyer verification path. Complex multi-column layouts, low-resolution scans, rotated pages and overlapping tables may require review. Page rendering, model latency and output length affect completion time; retries are bounded.
- PDFs beyond the scan limit are explicitly partial. The rendered page endpoint permits page navigation up to page 100; the original remains downloadable. The existing supplier intake file limit is 10 MiB, stricter than the parser's defensive 18 MiB cap.
- Commercial conditions are stored as raw statements. Applicability across product groups, conflicting terms, missing buyer SKU coverage, normalizations and award eligibility require later review and Phase 8 services. The prototype does not claim supplier identity verification or a production document sandbox.
- Phase 7D can reuse the job, strict extraction schema, real AI provider, page/image evidence and buyer review experience for Word or photographic sources after buyer acceptance. Do not start Phase 7D automatically.

**Phase 7C release recommendation:** conditional **NO-GO** for full phase acceptance until the two Excel-locked full-suite tests are rerun and the buyer checks the PDF page-preview workflow in a browser. The original and revised live quotation extractions passed their measured line and price checks, but visual-only source evidence remains explicitly pending review. Phase 7D remains unapproved.


## Phase 7 final status addendum — December 3, 2026

This report records the original Phase 7A implementation boundary and its historical verification; it is not the final status of the overall Phase 7 program. Phase 7B–7G adapters and review changes are documented in the later implementation reports. The final-source backend suite passed 134 tests and the frontend production build passed, but Phase 7 acceptance remains NO-GO because the latest integrated live replay was rate-limited/incomplete, visual/evidence issues remain, and browser UAT could not run with port 5174 unavailable. See [Phase 7 exit report](PHASE_7_EXIT_REPORT.md) for current blockers and evidence.
