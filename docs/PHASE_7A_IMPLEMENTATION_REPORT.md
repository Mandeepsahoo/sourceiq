# Phase 7A implementation report

## Scope and Phase 6 dependencies

Phase 7A adds a real, evidence-backed extraction path to the existing Supplier responses workspace. It reuses the Phase 6 original-file store, mailbox, published RFx/version association and revision-aware submission handoff. Baseline regression testing passed all 88 Phase 1–6 tests before implementation. The intake tests verified original files and email bodies, supplier/version/revision links, checksum-backed downloads, and restart persistence. No Phase 6 defect blocked this isolated extraction slice. The revised Golden RFQ was outside the smoke test.

## Implementation

| Area | Delivered |
| --- | --- |
| Source handling | Immutable originals, physical format classification, multiple AI-classified business purposes, and a bounded UTF-8 adapter for TXT and the email body already captured during intake. CSV intake preserves the original without parsing its table. |
| AI | A dedicated OpenAI Responses provider requests strict structured output. It forwards source segments as data with no model tools. It handles authentication errors, rate limiting, timeouts, malformed answers, refusals and incomplete responses. Transient failures retry at most twice after the initial attempt. Provider response IDs, model, available usage and latency are stored with the attempt. |
| Evidence | The backend checks exact excerpts and validates that the cited value occurs in the excerpt. Unknown values stay `null`. Unsupported references and model-directed instructions cannot produce an evidence-checked value. Source rows and untrusted claims remain available for review. |
| Persistence | SQLite creates an additive `extraction_source_run` table. It extends existing `ExtractionRun` history through a one-to-one relationship. Each attempt stores the immutable-source identity, parsed representation, raw model output, typed extraction, field evidence and issues. Normalized and buyer-approved data remain independent. |
| Processing | Sources move from received through queued and processing to extracted, partially extracted or failed. Runs deduplicate by source/configuration, guard against concurrent duplicate work, and preserve prior attempts. A retry creates a new attempt. A stopped or expired worker is recovered as an interrupted failure when the buyer revisits activity or retries. |
| Buyer experience | The existing supplier response detail has **Process document**, **Process response**, retry/reprocess, original downloads, run activity, checked excerpts and review issues. Buyer verification and supplier qualification remain pending independently of extraction. |

The schema, API contract and evidence semantics are documented separately. [Extraction schema](EXTRACTION_SCHEMA.md) · [Architecture](ARCHITECTURE.md) · [Data model](DATA_MODEL.md)

## Test evidence

### Baseline and isolated automated tests

The Phase 1–6 baseline passed 88 tests. The final isolated backend suite passed **103 tests** with one existing Starlette/httpx deprecation warning. The 15 extraction tests use provider fakes where needed for deterministic schema, missing-value, exact-evidence, prompt-instruction, throttling, refusal, retry, concurrency and persistence cases. Tests exercise original bytes, revisions and cross-event isolation. Runtime extraction never reads the ground-truth manifest.

TypeScript and the Vite production build passed. The existing Phase 6 browser journey passed all **15 checks**, including original attachment hashing and persistence after a backend restart. The browser driver canceled the native save dialog, so the regression checked the served download bytes and headers. The existing frontend on **5174** returned a healthy backend response and the running API advertised the extraction route.

### Real OpenAI smoke test

The smoke test published an isolated fictional RFx, submitted two actual TXT documents as supplier revisions, and sent only their source segments to OpenAI. The configured provider returned `gpt-5.4-mini-2026-03-17`. The first run preserved quoted INR **37.80** and the revised file produced INR **48.65**. Both prices had checked evidence on line 3. The first response, run and source hash remained unchanged. The test verified real provider response metadata, persisted source hashes, raw output, the typed result and the original downloads.

The direct API and browser runs both passed. In the browser, **Process document** triggered extraction for each file. The buyer preview showed both prices, line 3 evidence and pending buyer verification after refresh. The two provider calls in the browser run took 6.27 and 3.54 seconds and returned 430 and 890 output tokens respectively. These timings describe this synthetic run only.

Run the opt-in live smoke from the repository root. It requires an OpenAI key and model in the server configuration. `EXTRACTION_OPENAI_MODEL` optionally overrides `OPENAI_MODEL`. The script isolates its database and originals and sends only its two fabricated quotes.

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.smoke_extraction
.\.venv\Scripts\python.exe -m scripts.smoke_extraction --browser
```

## Manual verification

1. Open SourceIQ on port 5174 and choose a published test RFx. Under **Distribute RFx**, select **Record response**. Associate a fictional supplier and attach a small UTF-8 `.txt` quotation. An entered email body can also be processed.
2. Open the saved response. Confirm the original file remains downloadable. Select **Process document** beside the file or **Process response** for all supported sources.
3. Check the price and original line excerpt under **Document extraction**. Confirm the result shows checked evidence and pending buyer verification. Refresh the page and confirm the same run remains visible.
4. Attach a revised quote with a changed price as a new supplier response revision. Process it and reopen the first response to confirm the earlier source and extraction are still present.

## Known limits and Phase 7B readiness

Phase 7A is a bounded text extraction foundation. Full spreadsheet, PDF, Word, photo/vision, MIME and structured questionnaire adapters require their own corpus and acceptance tests. Unsupported documents remain in the response. The text parser sends up to 24,000 characters or 400 non-blank lines and records partial extraction when it reaches either limit.

Evidence checking verifies the cited text and source coordinates. It does not establish semantic applicability, certificate validity or buyer approval. The app preserves separate source observations and revisions. Conflict reconciliation, buyer verification and accepted-data selection are future work. Background execution is local to the app and interrupted jobs require an explicit retry.

Phase 7B can reuse the source segment and evidence interfaces, run history, provider and inbox. It should add and validate one format-specific adapter at a time, beginning with the agreed scope for Phase 7B. This increment includes no Phase 7B implementation.


## Phase 7 final status addendum — December 3, 2026

This report records the original Phase 7A implementation boundary and its historical verification; it is not the final status of the overall Phase 7 program. Phase 7B–7G adapters and review changes are documented in the later implementation reports. The final-source backend suite passed 134 tests and the frontend production build passed, but Phase 7 acceptance remains NO-GO because the latest integrated live replay was rate-limited/incomplete, visual/evidence issues remain, and browser UAT could not run with port 5174 unavailable. See [Phase 7 exit report](PHASE_7_EXIT_REPORT.md) for current blockers and evidence.
