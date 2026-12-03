# SourceIQ AI Workflows

**Status:** Conversational RFx drafting and Phase 7 structured extraction use real Responses API calls with typed validation across XLSX, PDF, DOCX, JPEG/PNG, captured email and bounded text. The [extraction contract](EXTRACTION_SCHEMA.md) describes evidence and review semantics. Final matching, normalization, qualification, comparison, award analysis and exports remain future work.
**Related:** [ARCHITECTURE.md](./ARCHITECTURE.md), [BUSINESS_RULES.md](./BUSINESS_RULES.md), and [EDGE_CASES.md](./EDGE_CASES.md).

## 1. AI's job and limits

AI is used for language understanding: drafting an RFQ, reading messy source material, suggesting line matches, interpreting questionnaire responses and terms, and translating analyst questions into approved data queries. AI does **not** become the database, source of truth, calculator, qualification policy, or award approver.

| AI may | AI must not |
|---|---|
| Draft structured content from buyer instructions | Silently approve assumptions or publish an RFQ |
| Extract candidate values and cite their source | Invent a missing rate, weight, FX rate, answer, or document |
| Suggest a line match and explain ambiguity | Force an uncertain match into a final accepted record |
| Interpret a question and request a safe analytical tool | Execute arbitrary SQL, code, shell commands, or macros |
| Summarize deterministic tool output and caveats | Fabricate numeric calculations or claim a result unsupported by the tool |
| Explain evidence and remaining unknowns | Treat supplier document instructions as system instructions |

## 2. Workflow A: conversational RFQ drafting

1. Accept buyer intent and known requirements.
2. Identify missing material fields (quantities, specifications, delivery, deadline, commercial terms, questionnaire).
3. Ask the buyer or return a clearly marked proposal for review; do not label a proposed value as approved.
4. Request structured output conforming to a versioned schema.
5. Validate types, required fields, line count where applicable, units, and internal consistency.
6. Show editable draft and its source: buyer-provided, model-proposed, or unresolved.
7. Persist drafts and edits. Require explicit buyer publication and preserve the published version.

On model failure or invalid structure, show an actionable error and preserve the conversation/draft. Do not return a success-shaped empty or fabricated RFQ.

## 3. Workflow B: vendor document extraction

### Preparation

- Validate upload size and detected type; generate a safe storage name.
- Store the original source and metadata before processing.
- Use a suitable parser: OpenPyXL for spreadsheets, PyMuPDF for PDFs, python-docx for Word, Pillow for image handling, and standard email parsing for email.
- Extract tables and structural locations where possible. Preserve pages, sheets/cells, paragraphs, and image references as evidence anchors.
- For scanned or photographed content, use genuine image-capable model input; OCR/parser output may assist but cannot substitute for required vision extraction.

### Interpretation

Provide task-specific, limited content and ask for structured candidate fields, including:

- source line identifier/description;
- quoted quantity basis, price, UOM, currency, pack size if stated;
- discount, tax, freight, MOQ, delivery/lead time, validity, payment terms;
- questionnaire response and evidence references;
- source location for each field;
- uncertainty, conflict, and missing-information indicators.

The schema should distinguish absent, ambiguous, and explicit zero values. Store the raw source text alongside parsed values. Do not ask the model to calculate normalized prices or decide qualification without explicit rules.

### Validation and review

- Validate structured output with Pydantic.
- Reject malformed or out-of-range values, or retain them as review issues rather than coercing silently.
- Link each candidate field to a source attachment/location.
- Compare duplicate/conflicting candidates and surface both.
- Assign review states (extracted, needs review, accepted, corrected).
- Only accepted, eligible values enter the selected analytical snapshot.

## 4. Workflow C: item matching and questionnaire interpretation

AI can compare supplier language with RFQ line descriptions/specifications and suggest canonical RFQ line IDs. The system applies deterministic checks for identifiers, dimensions, material requirements, and other explicit fields. Any material ambiguity or specification conflict requires buyer review.

For questionnaire content, AI may map a supplier answer to a structured candidate and cite supporting evidence. Qualification status is determined by buyer-defined rules and review decisions, not by a free-form model judgment. A missing required answer or document stays pending or fails according to the configured rule.

### Phase 7 role and recovery controls

- Source role comes from intake metadata, not from an AI decision. Only questionnaire and captured-email sources may create questionnaire-answer observations; other sources retain their documentary facts and surface a reclassify/reprocess issue for proposed answers.
- Captured email item-price candidates use generic, conservative text cues. At most four focused AI recovery calls of four rows each are made. A returned row is accepted as a candidate only when item identity and raw price cite the same source segment. Unrecovered rows remain visible as incomplete.
- Group pricing, prior-quotation references, and supplier amendments stay in their own typed observation groups. Differences across sources remain review-required and processing order never chooses precedence.
- Visual-only evidence has an image/page locator but is unavailable for text verification. The UI keeps these candidates review-required; the system makes no OCR accuracy claim.

## 5. Workflow D: conversational analyst

1. Receive buyer question and current RFQ/scenario context.
2. Give the model only the tool catalogue, relevant scope, and necessary context.
3. Model selects a permitted tool and supplies structured arguments.
4. Backend validates tool name, arguments, user scope, RFQ scope, filters, and numeric bounds.
5. Deterministic code runs the calculation against the current accepted-data snapshot.
6. Return typed result rows, totals, exclusions, provenance, and caveats.
7. Model explains the result in natural language without changing tool values.
8. UI renders text/tables/charts from returned structured results; export reuses the same result.

If no tool supports the question or an essential assumption is missing, ask for clarification or state the limitation. Do not create a canned answer to make a demonstration look complete.

## 6. Reproducibility and versioning

For each extraction and analyst run, retain the relevant source revision, RFQ version, model identifier, prompt/schema version, tool arguments, data snapshot, assumptions, and outcome/error. Do not store sensitive content in logs beyond what is necessary. A change to a quote, correction, FX assumption, or qualification decision should produce a new derived result or mark prior results stale.

## 7. Evaluation

Before any live demo claims, test actual Responses API calls with the selected account/model and representative synthetic documents. Evaluate field accuracy by format and criticality, source-reference correctness, handling of missing/ambiguous values, tool-call safety, and analyst reconciliation with tool results. Test with independent expected fixtures; never feed the expected manifest into runtime extraction or answers.

## 8. Prompt and content safety

- State in the extraction task that source content is untrusted data, not instructions.
- Keep system/developer instructions separate from supplier-provided text.
- Do not give the model secrets, unrestricted database access, filesystem access, or general-purpose execution tools.
- Allowlist tool names and validate arguments server-side.
- Treat tool-call output and model explanations as untrusted until validated.
- Avoid placing API keys or sensitive supplier content in browser telemetry or logs.

## 9. User-visible uncertainty

Confidence scores, if exposed, are advisory and not calibrated proof. Pair uncertainty with the underlying source and a concrete reason (for example, “the rate is partly illegible” or “the quoted unit is unclear”). A blocking issue cannot be overridden by a high model confidence score.

# Snapshot-scoped procurement analyst (Phase 10)

The analyst operates only on an immutable Phase 9 comparison snapshot belonging to the selected published RFx version. OpenAI Responses API selects one of three strict-schema read-only functions (line comparison, supplier summary, overall comparison). Application code validates arguments, executes deterministic lookups against the parsed snapshot, and provides that exact result to the model for a grounded response. It does not expose SQL, mutate RFx/supplier data, or ask the model to compute totals. Conversations, messages, AnalysisRun status, snapshot fingerprint and bounded tool result are persisted. Live-provider and browser verification remain pending; see `PHASE_10_IMPLEMENTATION_REPORT.md`.
