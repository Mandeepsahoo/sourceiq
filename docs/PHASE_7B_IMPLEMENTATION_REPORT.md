# Phase 7B Excel quotation intelligence

## Phase 7A readiness and implementation

The Phase 7A baseline passed 103 backend tests before implementation. Phase 7B reuses the published RFx and supplier submission handoff, immutable document store, OpenAI provider, extraction-run history and existing response detail screen. The live checks use a disposable RFx and fictional suppliers. The original demo workbook is passed through the same simulated supplier response and `Process document` path as an uploaded workbook.

- OpenPyXL preserves populated cells, worksheet and range coordinates, formal tables, possible headings, blank rows, merged anchors, hidden rows and columns, number formats, raw formulas, and available cached results. The parser opens XLSX with macros and external links disabled. It records uncached formulas as unreadable.
- OpenAI receives bounded row groups with relevant headings and a small issued RFx context containing the event reference, version, category and requested item codes/descriptions. The prompt separates buyer context from supplier evidence. The model has no execution or sourcing tools.
- The structured result separates product observations, quotation terms, conditional discounts and notes. The backend verifies cell citations and shows unresolved values for review. An explicit requested-demand column cannot become offered quantity. A pricing-basis citation can be recovered from the verified price's own header when that header literally contains the observed value. Raw provider responses remain in the run history.
- For a formal Excel table with a single recognized price column, the adapter compares emitted quote rows with the populated price cells. It retries missing candidates in up to eight small groups. Any remaining omissions are reported; the parser never supplies a quote as a fallback.
- Document Intelligence shows raw quote lines, commercial terms, the original workbook link, worksheet-cell evidence, review issues and queued/completed row groups. Retry and reprocessing preserve earlier runs and response revisions. SQLite startup adds nullable progress columns to the existing extraction-source table.

No price normalization, SKU acceptance, supplier qualification or award functionality was added. [Extraction schema](EXTRACTION_SCHEMA.md) · [Measured evaluation](qa/phase-7b/EXCEL_EXTRACTION_EVALUATION.md)

## Verification

- Final backend suite **111 passed**, including eight new Excel tests. Model fakes used by automated tests stay isolated from runtime. The suite reported one existing Starlette/httpx deprecation warning.
- The frontend production build passed. The existing application on port 5174 returned healthy API status and advertised the extraction route.
- The live Phase 7A text regression extracted **₹37.80** and then **₹48.65** from revised synthetic text, with checked evidence and the original revision preserved.
- Chrome verified that the final preview rendered all 30 Vendor A price rows, preserved the original workbook link and the `Commercial Offer!D8` citation, and survived refresh. Requested demand appeared separately from the unset offered quantities. The revised independent workbook showed both changed prices and the 800-tray discount condition. The earlier revision remained readable, and the duplicate and missing-currency case displayed its review flags.
- The final live evaluation found **30/30 Vendor A rows** and **37/37 expected rows** across the four workbooks. All **37 raw prices** tied to the intended source cells and all **683 citations** verified independently. The 33 withheld values and eight rows needing review remain explicit in the evaluation. The original fixture's bytes matched its independent recorded hash.

## Manual verification on port 5174

1. Open **Supplier responses → Open seeded demo RFx**. If the seeded event is still a draft, set a future response deadline in **Scope**, then use **Review & publish** and confirm publication.
2. Open **Distribute RFx → Invitations**. Select Aster Vale Carton Works, preview the invitation and confirm simulated dispatch. Use **Simulate reply** for that supplier. If the response already exists, open it from **Responses** instead.
3. Open the Aster Vale response and select **Process document** next to `SYN-01_aster_vale_quotation.xlsx` under **Document intelligence**. Follow the row-group progress and open **Cell evidence** on a quote line. Compare the price and basis with the downloadable original.
4. To test a revision, upload a separate fictional quote using **Record response** and select the earlier supplier response as the predecessor. Process the new workbook and reopen the earlier one to compare the saved quotes. Use **Retry extraction** for failed processing or **Reprocess document** to explicitly start another run for the same source.

## Known limitations

- The adapter handles XLSX. Legacy XLS, CSV table extraction, PDF, Word and images require their own adapters. An Excel formula's saved cache may be stale. The app preserves it as a quoted source value without recalculation.
- Workbook scanning is capped at 16 sheets, 400 rows per sheet, 96 columns, 2,400 populated cells, 90,000 characters and 24 row groups. Per-cell text over 3,000 characters is skipped with a visible partial-extraction issue. Archive expansion is capped at 32 MiB. Use a narrower source or open the original when any bound is reached.
- Excel can encode currencies in number formats. The app preserves explicit symbols and codes, but ambiguous symbols, e.g. `$` with no currency code, still require buyer clarification. It preserves raw numbers and number-format metadata. It does not reproduce all Excel rendering behavior.
- The four live workbooks are a targeted corpus, rather than a production accuracy estimate. Complex free-form layouts, unusual numeric formats, and commercial scope spanning multiple unrelated tables may still require buyer review. Checked evidence establishes occurrence and location, while the buyer still confirms commercial applicability.

## Phase 7C readiness

**Ready for a scoped PDF adapter after buyer acceptance.** The existing job lifecycle, provider validation, source-coordinate model and inbox are reusable. Excel review and timing limits remain open for broader release. A Phase 7C acceptance run needs its own PDF corpus. PDF extraction was outside this increment.


## Phase 7 final status addendum — December 3, 2026

This report records the original Phase 7A implementation boundary and its historical verification; it is not the final status of the overall Phase 7 program. Phase 7B–7G adapters and review changes are documented in the later implementation reports. The final-source backend suite passed 134 tests and the frontend production build passed, but Phase 7 acceptance remains NO-GO because the latest integrated live replay was rate-limited/incomplete, visual/evidence issues remain, and browser UAT could not run with port 5174 unavailable. See [Phase 7 exit report](PHASE_7_EXIT_REPORT.md) for current blockers and evidence.
