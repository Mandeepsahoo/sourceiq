# SourceIQ User Journeys

**Status:** Proposed workflows; the application shell and empty draft-event creation slice are implemented, but the sourcing workflows below are not. See [PRD.md](./PRD.md) for product scope and [ASSIGNMENT.md](./ASSIGNMENT.md) for the source brief.

## 1. Journey map

The core journey is:

**Buyer intent → draft RFQ → buyer review and publication → vendor invitation → supplier submissions → extraction and evidence review → normalization and qualification → comparison → analyst questions → award scenario → buyer approval and export**

At every stage, the buyer can see which facts are supplied, inferred, missing, or accepted. AI assists interpretation; it does not publish an RFQ or approve an award on the buyer's behalf.

## 2. Category buyer: create and publish an RFQ

1. Buyer starts a new sourcing event and describes the packaging need in natural language.
2. The assistant asks questions about material gaps or proposes editable assumptions with clear labels.
3. A real model creates a structured draft: title, objective, 30 requested lines, quantities and units, delivery requirements, deadline, commercial terms, and questionnaire.
4. Buyer edits the fields and checks line specifications and mandatory questionnaire criteria.
5. The system validates required fields and points out unresolved assumptions.
6. Buyer explicitly publishes. The published version is frozen for this sourcing event; later changes create a new version and show what changed.

**Success:** the buyer can distinguish their instructions from model suggestions, and publication never happens implicitly.

**Failure path:** if the model is unavailable or output fails validation, preserve the draft conversation and show an actionable retry or manual-edit path. Do not fabricate a completed draft.

## 3. Category buyer: invite suppliers and receive submissions

1. Buyer selects five vendors and reviews the invitation preview.
2. Buyer sends using the configured channel. In a simulated mode, the application records an outbox event and labels delivery as simulated.
3. Each supplier responds using an existing supported format: XLSX, PDF, DOCX, JPG/PNG, or plain-text email/EML. Supporting documents and questionnaire evidence can accompany a response.
4. Buyer associates the submission to the correct vendor and RFQ if intake does not establish that association.
5. The system records receipt time, original files, submission revision, and processing state.
6. Buyer can open the original source at any time.

**Success:** supplier template compliance is not required; multiple files and revisions are traceable.

**Failure path:** unsupported, oversized, unreadable, or unassociated input remains preserved where safe and receives a clear error or association request. It is not treated as an empty successful response.

## 4. Category buyer: inspect extraction and resolve exceptions

1. The system parses document structure where possible and sends relevant content to the configured AI model for interpretation.
2. The buyer sees extracted values beside the original evidence and its location (for example, sheet/cell, page, paragraph, or image region where available).
3. Each material field shows a state such as extracted, needs review, accepted, or corrected.
4. The buyer accepts, corrects, or leaves a field unresolved. Corrections require a reason and preserve the original extraction.
5. The system identifies item matching ambiguity, missing lines, duplicate offers, conflicting values, unit or currency ambiguity, and missing documents.
6. Reprocessing a revised source creates a new extraction revision rather than silently overwriting accepted decisions.

**Success:** no model confidence score overrides missing evidence or a blocking validation.

## 5. Category buyer: compare vendors

1. Buyer opens a 30-row comparison with five vendor columns.
2. Each cell makes the original quote and normalized value distinguishable.
3. Missing quotes display as “not quoted,” never zero. Incomplete coverage and unresolved exceptions are visible before totals.
4. The buyer filters by qualification or review status and sees which filter is active.
5. Selecting a cell opens source evidence, transformations, and correction history.
6. An accepted correction recalculates affected results and invalidates or refreshes dependent analysis snapshots as appropriate.

**Success:** a vendor is not labeled cheaper on an incomparable or incomplete basis.

## 6. Category buyer: ask the analyst

1. Buyer asks an unprepared natural-language question, such as a coverage, price, exception, FX scenario, or qualification question.
2. The model interprets intent and chooses among validated, read-only tools scoped to the active RFQ.
3. Deterministic application functions calculate numerical results.
4. The answer explains its scope, filters, basis, assumptions, caveats, and relevant evidence.
5. Buyer asks a follow-up that changes a constraint or assumption. The UI shows what changed and retains the prior scenario for comparison.
6. Buyer can inspect the underlying rows and export the same result.

**Success:** answers come from current RFQ records, not canned response text or fixture IDs. If a necessary assumption is unknown, the assistant asks or reports that it cannot calculate the answer.

## 7. Category buyer and VP: prepare and review an award

1. Buyer chooses an objective and whether to exclude suppliers that fail or have pending mandatory qualification.
2. The system compares feasible single-vendor and/or split-award scenarios supported by available data.
3. Each recommendation shows assigned lines, coverage, cost basis, exclusions, unresolved terms, and known limitations.
4. If any requested line is unawarded, the result is explicitly partial and cannot be approved as a complete award.
5. Buyer inspects supporting quotes and qualification evidence and saves a proposed recommendation.
6. VP reviews the same evidence-backed summary, challenges the assumptions, and requests a scenario change if needed.
7. Authorized buyer records approval or rejection. The system never issues an award automatically.
8. Buyer exports a reproducible comparison and recommendation.

**Success:** UI and export use the same calculation snapshot; approval does not erase prior scenarios.

## 8. Supplier response revision journey

1. A supplier sends a revised document or clarifies a term.
2. Buyer attaches it as a new submission revision and identifies whether it supersedes an earlier response.
3. The system extracts the new content and displays material differences.
4. Buyer decides which version is authoritative; prior accepted values and audit history remain accessible.

**Success:** a revised price never silently changes an already reviewed or exported award.

## 9. Journey-wide states and plain-language meanings

| State | Meaning to the buyer |
|---|---|
| Received | The source arrived and is stored; interpretation may not have started |
| Processing | The application is reading the source |
| Needs review | A person must resolve or accept an uncertain material value |
| Accepted | The buyer has approved this value for the current analytical snapshot |
| Corrected | A buyer changed the extracted value; original and reason remain available |
| Failed | A technical step did not complete; the source and previous accepted data remain intact |
| Pending qualification | Required evidence or a buyer decision is missing |
| Not quoted | Supplier did not provide an eligible quote for this requested line |
| Partial scenario | At least one requested line is not awarded |
| Simulated delivery | The application recorded a simulated send; it does not prove email delivery |

## 10. Journey measures

Validate whether buyers can complete each journey, find the source of a value, identify an incomplete quote, understand why a supplier was excluded, and reproduce an exported total. These are test questions, not claimed research findings.
