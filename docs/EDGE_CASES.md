# SourceIQ Edge Cases and Exception Handling

## Phase 5 checkpoint limitations

- The historical TC-503 workbook and original filename could not be recovered. The canonical synthetic workbook matches 30/30 source rows. Three original active attachment probes remain unexecuted. Benign and controlled defensive coverage is recorded in the QA evidence.
- The saved Golden RFQ has an older deadline, contract, payment terms, warehouse coverage, and qualification set. Its source rows match the workbook. Reconcile the commercial record and explicitly verify which budget applies before using it for supplier dispatch.
- The local prototype has no authentication or tenant security boundary. Tested RFx isolation covers record association inside one workspace.
- A second development launcher invocation was previously observed taking another Vite port. Use the displayed URL or verify the existing listener on 5174 before starting another instance.

See the [engineering checkpoint](qa/phase-5/PHASE_5_CHECKPOINT.md) for release evidence.

## Phase 7 document-intelligence limitations

- A source-stated itemized email price missed by the first structured response receives bounded focused recovery. If identity and price still lack same-row evidence, the row remains unconfirmed and the source stays available. Group rates are never expanded to buyer SKUs.
- Scanned, photographed, rotated or low-resolution pages may produce vision candidates, but those fields have unavailable text evidence and require visual review. The current pipeline does not claim OCR, deskew, or pixel-to-field verification.
- DOCX nested tables and content in tracked changes, comments, footnotes, text boxes, and embedded images may not be extracted. A limitation issue directs the reviewer to the original.
- A prior quotation named but not attached remains unresolved. The system does not retrieve vendor historical prices or carry prior terms forward.
- Questionnaire answers from quote, certificate or technical-support sources are not accepted as questionnaire responses. Reclassify and reprocess the original if that role was wrong.
- Cross-document differing terms or prices remain review-required. Processing order does not determine which observation supersedes another.
- Raw AI observations are not buyer-approved values. SKU acceptance, financial normalization, qualification decisions, comparisons, analyst calculations, optimization and awards are not part of Phase 7.

**Status:** Required behaviors for future implementation.  
**Related:** [BUSINESS_RULES.md](./BUSINESS_RULES.md) and [TEST_PLAN.md](./TEST_PLAN.md).

## 1. State vocabulary

Use distinct states instead of a generic blank:

- **Not quoted:** no offer was found for the requested line.
- **Missing:** a required value or evidence item was not supplied.
- **Ambiguous:** source has multiple plausible interpretations.
- **Unverified:** data or a document exists but has not been validated.
- **Needs review:** a buyer decision is required.
- **Accepted:** buyer has accepted a value for analysis.
- **Corrected:** buyer changed a candidate value; original and reason are retained.
- **Failed:** processing did not complete; this does not mean the supplier failed qualification.
- **Zero:** an explicit quoted numeric zero, only if supported by source and context.

## 2. Required edge-case matrix

| Case | Required handling | Blocks |
|---|---|---|
| Three of 30 lines absent | Show 27/30 coverage and three “not quoted” lines; never insert zero rates | Complete award for those uncovered lines |
| USD quote | Preserve USD source values; apply only a visible, dated or explicitly illustrative INR FX assumption | INR comparison if no approved rate |
| Per-100 quote | Divide by 100 only when “piece” matches the canonical RFQ unit and the quote basis is clear | Normalization when basis is unclear |
| Per-box quote | Require known pieces per box and compatible product definition | Normalization when pack size is unknown |
| Per-kg price | Require SKU-specific accepted weight for per-carton comparison | Per-carton normalization if weight is missing |
| Discount in footnote | Capture original wording, citation, scope, conditions, and order; apply only after review | Discounted comparison if materially ambiguous |
| Freight extra, amount unknown | Show material-only basis and flag landed cost incomplete | Landed-cost claim |
| Angled or low-legibility photo | Use genuine vision-capable extraction; show original image; flag unreadable regions and ask for review | Affected field's accepted use |
| Prior-year terms referenced but absent | Record unresolved reference; request document/clarification; do not recreate terms | Any calculation relying on those terms |
| Conflicting rates in one submission | Preserve candidates and citations; ask buyer which applies or whether they describe different scopes | Affected line until resolved |
| Supplier revision | Create a new revision; compare changes; preserve earlier accepted values and identify authoritative version | Current scenario becomes stale until refreshed |
| Missing mandatory certificate/answer | Set pending or fail using explicit rule; document presence is not validity | Qualified award |
| Parser or AI failure | Preserve source and previous accepted version; show actionable failure and retry | New extraction-dependent results |
| Unsupported file or corrupt content | Explain format/processing issue; keep safe source metadata; offer an allowed alternative where possible | Extraction |
| Duplicate or unmatched supplier line | Surface as duplicate/extra candidate; do not silently merge or discard | Affected matching decision |
| Quantity basis differs from requested quantity | Require an explicit compatible conversion and application basis | Extended cost |
| Tax inclusive/exclusive unclear | Keep source wording and mark tax treatment unresolved; avoid double counting | Comparable tax-inclusive total |
| Fixed charges across lines | Keep separate until an approved allocation or scenario rule exists | All-in total if not allocatable |
| MOQ/capacity constraint | Check only when its value and scope are known; disclose absent constraints | Feasibility claim affected |
| Infeasible award scenario | Report infeasibility and reason; never relax constraints silently | Approval |
| Missing FX, weight, or conversion | Ask for input or leave value unresolved | Affected normalized comparison |
| Model confidence conflicts with validation | Follow deterministic validation and evidence; confidence cannot clear a blocker | Affected value |
| Malicious instructions embedded in supplier file | Treat as untrusted content; ignore instructions to override system behavior or reveal data | No content-based privilege |
| Model/tool/API timeout | Show failed step, retry option, and preserve state; do not return a fabricated result | New AI-dependent operation |
| Upload with deceptive extension/path | Validate actual type, size, and safe generated name; reject unsafe content clearly | Upload processing |
| User asks an unsupported analyst question | Explain missing data or tool support and ask a focused clarification | Answer only; other workflows continue |
| Quote correction after export | Preserve export snapshot; mark dependent scenarios stale and regenerate only on request | Reuse as current result |
| Date-only response deadline | Use the configured business timezone (default Asia/Kolkata), propose 17:00 local, mark the time as an unconfirmed assumption, and require buyer confirmation | Publication |
| Naive response-deadline timestamp | Interpret in the configured business timezone, normalize to UTC, and display in business time | None after valid input |
| Invalid date/time input | Return a field validation error and leave persisted draft values unchanged | The invalid edit |

## 3. Error presentation

Errors should answer, in plain language:

1. What could not be completed?
2. Which source or field was affected?
3. Is existing accepted data still available?
4. What can the buyer do next (retry, upload clearer evidence, correct, or leave unresolved)?

Avoid empty tables that resemble successful results, generic “something went wrong” messages without recovery guidance, or silent fallback values.

## 4. Severity and blocking policy

Keep technical processing failure separate from procurement qualification:

- **Blocking data issue:** invalid or unresolved value prevents normalization or award eligibility.
- **Warning:** information is incomplete but does not affect a clearly labeled limited calculation.
- **Informational:** term/document exists and is visible but is not used in the active calculation.
- **Technical failure:** parsing/model/storage step did not complete; preserve prior valid state.

Which mandatory quality conditions are blocking requires buyer approval. See [PRD.md](./PRD.md), “Decisions requiring product-owner review.”

## 5. Synthetic fixtures

All generated supplier identities, commercial statements, questionnaire responses, certificate-style artifacts, and historical records are fictional. Certificate samples visibly state that they are not valid and must not qualify a real supplier. The photographed rate card intentionally contains ambiguous printed characters; its intended test values are kept only in the test ground truth. The email's per-kg price cannot be normalized because no SKU-specific carton weights are included. The cited prior-year quotation is not supplied and its terms remain unknown.

## 6. Requirement spreadsheet import follow-up

- **Original TC-503 upload.** The earlier handler discarded failed upload metadata and workbook bytes. A later buyer attachment and Downloads copy match the generated canonical fixture by SHA-256. The original filename and bytes remain unavailable. The canonical 30-line control passed with the exact TC-503 prompt. [Recovery and retest evidence](qa/phase-5/PHASE_5_RELEASE_GATE.md#tc-503-and-document-boundary-follow-up)
- **Workbook content and import authority.** SourceIQ determines import intent from the buyer's message before providing worksheet data to the model. File-only turns and workbook review questions preserve the structured draft. Mapping output may describe columns only and cannot apply RFQ terms. [Defensive QA evidence](qa/phase-5/PHASE_5_RELEASE_GATE.md#tc-503-and-document-boundary-follow-up)
- **Concurrent edits and interrupted turns.** The browser's revision is checked on form saves, assumption approval and publication. A conflict preserves the unsaved form until the buyer chooses to load the latest draft. Processing ownership is checked on the local backend host. If worker liveness cannot be queried, the existing 15-minute lease remains the fallback. Draft responses read line items and import reports in the same SQLite snapshot. [Closeout evidence](qa/phase-5/PHASE_5_RELEASE_GATE.md#closeout-for-stale-edits-interrupted-turns-and-import-snapshot-consistency)
- **Workbook structure.** XLSX and UTF-8 comma-delimited CSV are supported with bounded sheet and file sizes. Titles before the selected header, blank or formatting-only rows, repeated headers and recognized totals are explicitly excluded. Competing headings, a plausible procurement sheet with no mapping, missing source values and duplicate codes require review. Workbooks with data outside the supported bounds should be narrowed before upload.
- **Source cell limitations.** Supply verified values for mapped cells containing formulas or Excel errors. Use an identifiable source item code and unit. Technical specification text is retained as provided, with header labels where multiple columns contribute. The upload does not generate codes, infer quantities or select a unit when it is unclear.
- **Correction and retry.** An unresolved row blocks the whole upload. Correct the source workbook and re-upload it. An incomplete provider response leaves draft data intact and can be retried from its report. Successful files and row references persist in SQLite. Blocked reports describe the current attempt. After refresh, re-upload the source to reproduce a blocked report.
- **Duplicates.** Re-uploading identical bytes reports the prior completed import and adds zero rows. A changed workbook that reuses existing item codes is flagged for review and leaves existing draft rows available.

## 7. Composer attachment limits

- Each buyer message supports one staged XLSX or UTF-8 CSV. Upload and removal operate on the active RFx version. Accepted files stay linked to their messages and are retained in SQLite.
- Upload accepts the file envelope and format. Parsing runs after Send, so a structurally invalid workbook can stage successfully and then receive a parsing error. Retry the saved message for transient failures. If the source is malformed, attach a corrected file in a new message.
- Supplier quotation detection uses document naming, worksheet headings and offer signals. A likely quotation is held for reference confirmation. Supplier quote-to-requirement conversion and supplier intake remain separate workflows.

## 8. OpenAI provider rate limits and quota

- A provider HTTP 429 is a technical failure, not a buyer-input validation error. Keep the buyer message saved and expose the retry action.
- When the provider explicitly returns an insufficient-quota/billing code, tell the buyer to restore project API credits or adjust its billing limit before retrying. For other 429 responses, explain the rate-limit wait and retry path.
- Do not repeatedly retry live requests while the provider is rejecting them. This application cannot restore account credits or change project limits.
- Verified 2026-12-03 against the reported RFx co-pilot failure: the isolated backend log recorded `RateLimitError`; the live response body/code was not retained, so this specific turn cannot be conclusively classified as quota exhaustion versus request throttling. The co-pilot now returns distinct actionable messaging when a recognized quota code is present. Focused mocked regression: 2 passed; the API key was not used in the test.
