# SourceIQ Data Model

**Status:** The logical schema is implemented in SQLModel. Buyer-created conversations and RFx drafts persist in SQLite. The synthetic demo seed still populates only buyer requirements, vendors, questionnaire definitions, and historical spend; supplier-response and analysis tables remain empty in the pre-response database.
**Database:** SQLite through SQLModel. See [ARCHITECTURE.md](./ARCHITECTURE.md) and [BUSINESS_RULES.md](./BUSINESS_RULES.md).

## 1. Design principles

- Keep supplier-provided values separate from normalized and calculated values.
- Keep source files and field-level evidence traceable.
- Use stable IDs for RFQ lines and records; do not match by display row position.
- Preserve revisions and accepted history rather than overwriting them.
- Represent missing data as missing or unresolved, never as numeric zero.
- Store explicit currency, UOM, quantity basis, and units for every price.
- Keep this model small enough for a single-user prototype; do not build a generic enterprise master-data platform.

## 2. Relationships at a glance

```text
RFQ ──< RFQVersion ──< RFQLine
                    ├─< RFQQuestion
                    └─< Invitation >── Vendor
RFQ ──< RFxConversation ──< RFxConversationMessage

RFQVersion ──< Submission >── Vendor
                 ├─< Attachment
                 ├─< ExtractionRun ──< ExtractedQuoteLine ──< QuoteTerm
                 │                    ├─< QuestionnaireResponse
                 │                    └─< ReviewIssue
                 └─< AuditEvent

ExtractedQuoteLine ──< NormalizedQuoteLine >── RFQLine
QuestionnaireResponse ──> QualificationDecision

RFQVersion ──< AnalysisRun ──< AwardScenario ──< Allocation
```

`<` means “one record can have many of these.” Exact SQLModel class names and whether some records share a table are implementation choices, provided the behavior and history are preserved.

## 3. Core entities

### RFQ

Represents a sourcing event independent of a particular draft or published version.

- `id`: stable primary key
- `title`, `objective`, `status`: draft, published, closed, or archived
- `created_at`, `updated_at`

### RFQVersion

Immutable snapshot of requirements used to solicit and compare quotes.

- `id`, `rfq_id`, `version_number`
- `delivery_location`, `delivery_date`, `response_deadline`
- `base_currency` (initial proposal: INR)
- `commercial_basis` and explicit terms
- `published_at`, `created_by`
- `supersedes_version_id` (optional)
- field-level provenance identifying buyer-provided values, proposed assumptions, and buyer-approved assumptions

Published content should not be edited in place. A material change creates a new version; submissions and analysis identify the version they answered.

### Procurement dates and timestamps

`delivery_date` is a calendar date and remains a `date`; it is not converted through UTC. `response_deadline` is an instant stored as UTC. An ISO timestamp with an offset keeps its instant, while a timestamp without an offset is interpreted in the configured RFx business timezone (default `Asia/Kolkata`). A date-only response deadline is provisionally set to 17:00 in that timezone, recorded as a separate unconfirmed assumption, and blocks publication until a buyer confirms it. The UI displays deadlines in the configured business timezone.

Persisted timestamp columns use timezone-aware application types and UTC values. SQLite does not retain timezone metadata in its native datetime representation, so the SQLAlchemy type restores UTC awareness when loading rows; existing naive SQLite timestamps are interpreted as UTC. No database reset or data rewrite is required.

### RFQLine

- `id`, `rfq_version_id`, stable `line_code`
- canonical description and required specifications (for example dimensions, ply, material/strength)
- requested quantity and canonical UOM; quantity may be unknown in an editable draft but is required before publication
- optional known conversion attributes, such as SKU-specific weight, only when supplied/approved
- required delivery conditions and line-level evaluation constraints

Do not populate unspecified weights or specifications with invented values.

### RFxConversation and RFxConversationMessage

Persist the conversational drafting session and its buyer/assistant messages against the sourcing event and working version. The working event, lines, questionnaire, terms, and field provenance are the source of truth for the live draft; the chat history is retained to support subsequent turns and traceability. The AI integration uses validated function calls for draft changes. Proposed values remain unconfirmed until a buyer approves them or directly edits the field.

### Publication snapshot

Buyer turns persist their state and processing owner. Staged buyer attachments retain bytes and a checksum in SQLite, tied to the conversation and then to the explicitly sent message. Accepted requirement imports retain original workbook bytes and row provenance. Draft revision checks protect browser edits, and reads use a consistent SQLite snapshot.

Publishing requires complete required fields, resolved proposed assumptions, and explicit buyer confirmation. The new published version freezes the buyer-facing title, objective and category alongside its commercial terms, delivery and deadline fields, line items, questionnaire definitions and provenance. A later revision has a reason and predecessor version link. The new draft and the previous published version coexist until the revision is published. Older versions remain available for download and response association.

### RFQQuestion

- `id`, `rfq_version_id`
- question text, answer type, mandatory flag
- expected answer or rule, if the buyer explicitly defines one
- evidence-required flag and applicability

### Vendor and Invitation

`Vendor` contains a fictional or approved supplier identity. `Invitation` joins a vendor to an RFQ version and records channel, invitation status, and whether sending was simulated. A simulated status must not imply actual delivery.

### Mailbox messages and documents

`MailboxMessage` records inbound and outbound envelopes, original body, source message identity when available, timestamps, version, optional supplier, invitation and submission. The inbound reply can link to the simulated invitation as its thread parent. A received response with unknown supplier retains its evidence before the buyer associates it.

`MailboxDocument` links an original byte object to its message. It records filename, media type, byte size, SHA-256, document role and repeated-file status. Multiple references can point to one byte object. The server derives relative storage keys from the hash and authorizes each download with the event, message and document relationship.

### Submission and Attachment

`Submission` associates a vendor response with an RFQ version and revision:

- `id`, `rfq_version_id`, `vendor_id`, revision number, received timestamp
- Phase 6 associated responses enter `awaiting_extraction`. An unassociated message has no `Submission` row. Qualification and quotation validation remain pending.
- supersedes/authoritative revision information

`Attachment` links the associated submission to the original mailbox document and stores its safe relative storage key and evidence metadata. A typed handoff exposes this key, the received email body and revision lineage to the later processing service. A revised quotation creates another submission and does not overwrite evidence from a previous revision.

### ExtractionRun

One processing attempt against a specific submission revision:

- `id`, `submission_id`, status, started/completed timestamps
- parser/version and model identifier
- prompt/schema version
- failure category and safe diagnostic message
- accepted-data snapshot relationship where needed

An unsuccessful run remains visible and does not erase earlier evidence. Phase 7A reuses `ExtractionRun` and adds one `ExtractionSourceRun` row per document or captured email-body attempt. The added table stores source and configuration hashes, lease owner, predecessor run, parsed content, raw provider attempts, validated observations, issues, and field-level evidence. The published version and supplier follow from `Submission`. The source ID resolves to the original mailbox document or message. The SQLite active-run index prevents multiple active attempts for the same response source and configuration. Existing data and extraction run columns stay intact.

Phase 7A keeps the typed observations in a per-source snapshot. The downstream `ExtractedQuoteLine`, `QuoteTerm`, normalization and decision tables retain their separate roles and are not populated by the foundation. See the [common extraction schema](EXTRACTION_SCHEMA.md).

### ExtractedQuoteLine

One interpreted supplier quote candidate. Store the source value as provided, not just its normalized result.

- `id`, `extraction_run_id`, source line identifier/description
- raw quantity basis, raw unit price as decimal text or precise decimal representation
- source currency, source UOM, quoted pack size where explicit
- item-match candidate and match state
- source reference (attachment plus page/sheet/cell/paragraph/image region where available)
- field review state, validation issues, and extraction provenance

An absent quote line is represented by no quote candidate plus a coverage status—not by a zero-priced record.

### QuoteTerm

Represents a commercial condition with its original wording, interpreted type/value, scope, applicability conditions, source reference, and review state. Examples include discount, freight, tax, MOQ, validity, lead time, and payment terms. Do not force prose into a numeric field if the meaning is unclear.

### NormalizedQuoteLine and Conversion

`NormalizedQuoteLine` links an accepted extracted quote to an RFQ line and stores derived values plus their inputs:

- source quote and target RFQ line
- conversion factor and its source/approval
- FX rate, direction, source and as-of date or labeled demo assumption
- normalized unit rate and extended amount
- applicable discounts/charges and calculation version
- comparison basis, calculation status, and unresolved blockers

Raw quote data remains unchanged if the FX assumption or conversion changes. Recalculate a new derived snapshot.

### QuestionnaireResponse and QualificationDecision

`QuestionnaireResponse` stores the vendor's raw answer, interpreted answer, linked question, evidence, and review state. `QualificationDecision` stores the explicit rule result (`pass`, `fail`, or `pending`), rationale, reviewer, timestamp, and rule version. Document presence alone does not prove the document is valid.

### ReviewIssue and AuditEvent

`ReviewIssue` records a blocking or non-blocking issue, affected entity/field, severity, state, and resolution. `AuditEvent` captures who/what changed, before/after references, reason, timestamp, and relevant source or transformation. Avoid storing secrets or unnecessary full document contents in audit messages.

### AnalysisRun, AwardScenario, Allocation

`AnalysisRun` stores question/intent, RFQ version, accepted-data snapshot, applicable filters and assumptions, tool outputs, and timestamps.

`AwardScenario` stores objective, constraints, eligibility policy, calculation version, completeness, totals, and approval state.

`Allocation` links an award scenario to a requested RFQ line, vendor, accepted quote, quantity, calculated cost, and evidence reference. Unawarded lines must be represented explicitly in the scenario result.

## 3.1 Seeded synthetic event

The reproducible generator creates one draft annual corrugated-packaging RFQ with 30 distinct line specifications and quantities, five fictional supplier master records, 15 buyer-defined questionnaire questions, and 30 historical-spend lines. Historical annual extended spend is computed from each record's quantity and historical unit rate and reconciles to **INR 40,000,000.00**.

The same seed intentionally creates no invitation, submission, attachment link, extraction run, extracted quote, questionnaire response, normalized quote, analysis run, award, or allocation. Actual response source files are stored separately as fixtures; they are not attached as if a supplier had responded.

## 4. Data types and constraints

- Use decimal-safe storage/calculation for currency and quantities; do not use binary floating-point for money arithmetic.
- Store currency codes and UOM identifiers explicitly. A label such as “box” is not a conversion factor.
- Store raw source strings even when a parsed numeric value is available.
- Validate positive quantities and conversion factors where applicable, but permit zero only when business meaning is explicit.
- Use foreign keys and uniqueness constraints for stable RFQ line codes within a version, vendor invitation membership, and revision numbering.
- Use UTC timestamps internally and present local time consistently in the UI.
- Retain enough provenance to reproduce derived values without requiring the AI to re-extract unchanged sources.

## 5. Snapshot and revision behavior

An analysis/award must refer to the RFQ version and accepted source revisions it used. When a quote, qualification decision, FX assumption, or accepted correction changes, create or invalidate a derived snapshot; do not silently make an old export appear current. The UI should tell the buyer when a saved scenario is stale.

## 6. Data lifecycle and privacy

The local prototype stores original uploads, so file retention and deletion behavior must be explicit before real supplier files are used. Synthetic fixtures should be clearly identified. Do not commit local databases, uploads, credentials, or confidential supplier data.
