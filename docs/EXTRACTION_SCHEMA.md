# SourceIQ common extraction schema

Schema `7g.1` extends the Phase 7A/7B/7C structure for supplier observations from one immutable document or captured email body. The Python types in [`extraction_schema.py`](../backend/app/extraction_schema.py) define the API contract sent to OpenAI and the structure validated before persistence. Older run snapshots remain readable.

## Extraction context

| Group | Fields |
| --- | --- |
| Run | Run ID, predecessor run, queue/start/finish timestamps, status, requested configuration fingerprint, parser/schema/prompt versions, actual model, provider response metadata and failure details |
| Response | Response ID, supplier ID, event ID, published RFx version ID and number, supplier submission revision and predecessor |
| Source | Original document ID or mailbox message ID for its captured body, SHA-256, physical format, parsed segments and exact locations |
| Classification | One or more business purposes, including `unknown`. Categories cover quotations and revisions, questionnaire responses, certificates, terms, proposals, datasheets and other supporting documents. |

Physical classification recognizes XLSX, CSV, PDF, DOCX, JPEG, PNG, captured email body, TXT and other formats. Bounded UTF-8 text, the captured email body, XLSX, PDF, DOCX, JPEG and PNG have extraction adapters. An EML attachment and its captured body remain distinct records; the captured body is extracted using envelope metadata from intake. A standalone `.eml` attachment is not parsed again as MIME.

Source role is retained from intake metadata and included in response activity. It is distinct from physical format and model-classified business purpose. Only a source explicitly classified as a supplier questionnaire or captured email may establish questionnaire answers; other role outputs are withheld from that section with a visible issue. The original bytes and raw model attempt remain available for reclassification and reprocessing.

## Observation groups

| Group | Covered fields |
| --- | --- |
| Quotation header | Reference, quotation date, validity, stated supplier and RFx identity, original currency |
| Quotation lines | Description, item codes, an explicitly referenced buyer SKU, specifications, dimensions and units, ply, GSM, bursting strength, stated price and currency, pricing unit and basis, offered quantity, buyer-requested quantity, MOQ, lead time, discount, freight, taxes, validity and conditions |
| Commercial terms | Payment, freight status and amount, taxes and duties, delivery and locations, validity, warranty/replacement and applicable conditions |
| Discounts | Type, value, scope, thresholds, conditions and original wording |
| Questionnaire | Question reference, original answer, optional yes/no interpretation, answer status and documentary wording |
| Supporting documents | Type, stated information, certificate reference, issuance and expiry dates, issuer and claims |
| Issues | Missing information, ambiguity, conflicting values, unreadable content, unsupported format, invalid source reference, partial extraction and processing limitations |

A source fact preserves `raw_value` as original text. Numeric interpretation, currency and unit normalization belong to later stages. For instance, `"0.00"` is a stated value only when it appears in the source. `not_stated`, `not_applicable`, `unreadable` and `conflicting` use `null` for an unresolved value. Conflicting quotations retain their source excerpts without choosing one as authoritative. An empty or unavailable group is `null` or an empty list according to its type.

## Evidence and review states

The model cites input segment IDs and exact excerpts. Each evidence record stores the extracted field path (for example `lines.0.quoted_price`), the document or captured email ID, original value, excerpt, and `checked`, `invalid` or `unavailable` status. The backend resolves locations from the parser after checking that the segment exists, the excerpt matches it and the stated value occurs as a whole value. A checked text excerpt is evidence of occurrence. Buyer review still determines whether it applies to the quoted product or commercial condition.

The location type supports text line, worksheet, cell address and source range, PDF page, paragraph/table, image region and email message reference. Text parsing emits actual line numbers and an email message reference where present. Excel emits actual worksheet and cell coordinates, with the containing populated row or merged anchor range. It retains the original cell text/value, available formula cache and number format. A failed citation retains a review issue without a verified location. Recognized model-directed instructions cannot serve as evidence.

PDF parsing emits original page numbers, text-block or table-cell IDs and PyMuPDF bounding boxes only when the library establishes them. Field evidence records the immutable document ID, literal source excerpt, extraction method and citation status. A checked PDF citation requires the excerpt and stated value to match the parsed source, including line wraps. A visual-only page has an image and page reference, but no verified text excerpt or bounding box; its observations stay review required. Persisted page coverage distinguishes processed, visual review, partial and failed pages. The PDF page preview is a bounded server-rendered PNG; the original remains downloadable.

The inbox shows AI extraction, checked evidence, review issues and pending buyer verification separately. DOCX citations resolve to paragraph/table cell coordinates and heading context. Image-only evidence carries an image region but remains unavailable for text verification; candidate values therefore require visual buyer review. Captured email line recovery is bounded to four focused batches of four candidate rows and requires same-segment evidence for item identity and price. Group pricing, prior-period references and amendments have separate observation types and do not change current line prices.

Phase 7 creates no buyer-approved observations, final SKU mapping, normalized costs, qualified suppliers or award decisions. Cross-document differences are observations marked review required, not a precedence decision. Reprocessing creates another source-run revision and does not overwrite the prior result.

## Storage and API

`ExtractionRun` records the attempt lifecycle. Its one-to-one `ExtractionSourceRun` stores the source hash, parsed representation, raw provider attempts, typed candidate result, evidence and issues. The original remains in Phase 6 storage. The result and status commit together. Excel run activity records completed and total row groups and the last processing heartbeat. A new retry or explicit reprocessing request links back to its predecessor.

Use `GET /api/distribution/events/{event_id}/responses/{response_id}/extraction` for scoped activity and document previews. Use `POST` on the same path with `source_id` for a single source or omit it to queue applicable sources. Use `predecessor_run_id` with a specific source for retry or reprocessing. The response is HTTP 202 with run metadata. Raw provider output is retained in SQLite and excluded from the browser response.
