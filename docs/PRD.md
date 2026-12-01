# SourceIQ Product Requirements

**Status:** Product specification. The application foundation and conversational RFx creation workflow are implemented. Supplier response intake, extraction, comparison, conversational analysis, and award capabilities remain requirements, not completed functionality.
**Primary source:** [ASSIGNMENT.md](./ASSIGNMENT.md). If this document and the assignment differ, the assignment wins unless the product owner approves a change.  
**Product:** AI-assisted strategic sourcing for corrugated packaging procurement.

## 1. Product summary

SourceIQ helps a category buyer turn a sourcing requirement and suppliers' existing documents into an evidence-backed comparison and award recommendation. It uses AI to interpret language and documents, while deterministic application code performs calculations and validates business rules. The buyer remains accountable for accepting extracted data and approving a recommendation.

The prototype is centered on one RFQ with 30 requested line items and five fictional vendors. Suppliers may answer in Excel, PDF, Word, image, or unstructured email, with questionnaire responses and supporting documents included.

## 2. Problem and outcome

Supplier quotes are difficult to compare because item descriptions, units, currencies, price bases, terms, and response completeness differ. Buyers currently reconcile these details manually and repeat the work when assumptions or stakeholder questions change.

**Intended outcome:** reduce repetitive transcription and make comparison and decision rationale easier to inspect. This is a product goal, not a measured result. Do not claim time savings, accuracy, ROI, or production readiness until they have been measured.

## 3. Users

| User | Needs | Product authority |
|---|---|---|
| Category Buyer (primary) | Draft and publish the RFQ, manage responses, resolve exceptions, compare bids, ask questions, and prepare an award | Owns review decisions and approves or rejects the proposed award |
| VP of Procurement (secondary) | Understand cost, coverage, qualification, trade-offs, risks, and evidence behind a recommendation | Reviews and challenges the recommendation; the initial prototype does not require a multi-step approval hierarchy |
| Supplier (external participant) | Respond using existing business documents and provide questionnaire answers and evidence | May submit or revise a response; does not need a mandatory SourceIQ account or template |

## 4. Goals and non-goals

### Goals

1. Draft an editable RFQ through a real AI conversation and require buyer review before publication.
2. Receive vendor responses without requiring a prescribed supplier template.
3. Extract commercial and questionnaire information from source documents using real AI, with citations and review states.
4. Align quotes to the 30 canonical RFQ lines and expose missing, uncertain, or ineligible values.
5. Normalize comparable values transparently and calculate totals deterministically.
6. Answer new natural-language questions from the current sourcing event's actual accepted data.
7. Compare feasible award scenarios and export results that reconcile to the same calculations shown in the UI.
8. Preserve source evidence, assumptions, revisions, corrections, and decisions.

### Non-goals for the first prototype

- Full source-to-pay, purchase orders, invoicing, or ERP integrations.
- Production SSO, multi-tenancy, complex role hierarchies, or production-grade authorization.
- Automated negotiation, contract execution, or autonomous award execution.
- Live FX feeds, comprehensive tax logic, or a claim of fully landed-cost optimization where terms are incomplete.
- A universal parser for every language and file type.
- Real email delivery as a prerequisite; simulated distribution is acceptable if clearly labeled.

## 5. Scope and product requirements

| ID | Requirement | Acceptance summary |
|---|---|---|
| F01 | Conversational RFQ drafting | A real model creates an editable draft with scope, lines, quantities, terms, delivery details, deadline, and questionnaire. Missing material facts are asked or labeled as unapproved assumptions. Edits persist. Publication is explicit and versioned. |
| F02 | Invitation and intake | Buyer can select five vendors and simulate or send invitations. XLSX, PDF, DOCX, JPG/PNG, plain text/EML and supporting attachments can be submitted. Submission status, revision, original file, and errors are visible. |
| F03 | Extraction and evidence | Format-appropriate parsing plus real AI interprets actual inputs. Extracted fields retain raw values and source locations. Invalid, conflicting, illegible, or unsupported results are surfaced. Reprocessing does not erase accepted history. |
| F04 | Matching and normalization | Supplier lines map to stable RFQ line IDs. Ambiguous matches, duplicates, unmatched items, incompatible UOM, and missing lines remain visible. FX and conversion assumptions are recorded and reversible. |
| F05 | Questionnaire and qualification | Answers and supporting evidence are linked. Explicit rules produce pass, fail, or pending. Missing mandatory evidence cannot pass by default. A buyer can review and record a decision. |
| F06 | Comparison | Show 30 RFQ rows against five vendor slots, with normalized and original values, coverage, evidence, status, and qualification. Totals reconcile to accepted data and disclose their cost basis. |
| F07 | Conversational analysis | A real model interprets new questions and calls validated, read-only tools scoped to the current RFQ. Code computes results. Responses cite data and assumptions. UI, charts, and exports use the same result snapshot. |
| F08 | Award recommendation | Compare feasible single-vendor awards and constrained split awards. Show allocations, coverage, cost basis, excluded offers, limitations, and rationale. Buyer approval is required; incomplete coverage cannot be approved as a complete award. |

Detailed system behavior is specified in [BUSINESS_RULES.md](./BUSINESS_RULES.md), [AI_WORKFLOWS.md](./AI_WORKFLOWS.md), and [EDGE_CASES.md](./EDGE_CASES.md).

## 6. Information requirements

The system must distinguish:

- **Requested data:** published RFQ and its versioned line specifications.
- **Source data:** the original supplier submission, files, email text, and supporting evidence.
- **Interpreted data:** AI-extracted values with source references and model/prompt provenance.
- **Accepted data:** buyer-reviewed values permitted in comparisons and award calculations.
- **Derived data:** normalized values, totals, qualification outcomes, analysis results, and award allocations, each reproducible from its inputs.

No quotation value, questionnaire answer, or demo-answer result may be seeded into runtime as though AI extracted it. Synthetic test fixtures may be created later, but expected test outcomes must be kept separate from runtime extraction and analytics.

## 7. Quality attributes

- **Traceability:** Every material value can be traced to a source and transformation.
- **Explainability:** Show plain-language reasons, calculation basis, and unresolved limitations.
- **Reliability:** A parser or model failure is visible, retryable, and does not replace a prior accepted result.
- **Privacy:** Do not expose API credentials in the browser or commit secrets or real supplier documents.
- **Usability:** Explain procurement and AI uncertainty in clear language; do not make a confidence score look like proof.
- **Reproducibility:** A saved analysis or award records the data snapshot and assumptions used.
- **Accessibility:** Keyboard navigation, readable contrast, labels, and non-color status cues are required for key workflows.

## 8. Success measures (targets to define; no results claimed)

Measure extraction accuracy by file format and critical field; normalization correctness; seeded-exception detection; award calculation correctness; analyst grounding against tool outputs; and user effort during a measured workflow. Define thresholds before using results as a release claim. See [TEST_PLAN.md](./TEST_PLAN.md).

## 9. Dependencies

### Product and external dependencies

- An OpenAI API account, valid API key, and a model available to that account that supports the required Responses API capabilities (structured output, tool calling, and image input as needed).
- User-approved product decisions listed below, especially qualification policy, commercial comparison basis, FX assumptions, and prototype publishing/distribution behavior.
- Future creation of clearly synthetic source files covering the response formats and exception cases; no extracted quote dataset is supplied by this documentation.
- A local runtime environment for Node.js and Python, and local storage permissions.

### Proposed implementation dependencies

| Area | Requested technology | Purpose |
|---|---|---|
| Web UI | React, TypeScript, Vite, Tailwind CSS, shadcn/ui | Buyer workflow and reusable interface components |
| API | Python, FastAPI, Pydantic | Typed HTTP endpoints and request validation |
| Persistence | SQLModel, SQLite | Simple local relational storage and typed models |
| AI | OpenAI Responses API | Real RFQ drafting, document interpretation, and tool-directed analysis |
| Document handling | OpenPyXL, PyMuPDF, python-docx, Pillow, Python email parsing | Read spreadsheets, PDFs, Word documents, images, and email |
| Optimization | OR-Tools | Solve constrained award scenarios where the problem and input constraints are explicit |
| Testing | Pytest plus suitable frontend tests | Verify rules, API behavior, and user-facing flows |

Package versions, current API capabilities, licensing, and platform compatibility must be checked during implementation. Do not add a dependency solely because it appears here if the repository has a compatible existing choice; document any approved substitution.

## 10. Assumptions

1. The first release is a single-user local prototype using fictional suppliers and synthetic documents.
2. The sourcing event is an RFQ for corrugated packaging in India, with INR as the base currency.
3. The canonical base unit is one finished carton only when the RFQ defines it that way. No conversion is valid without a known compatible factor.
4. A quoted price per 100 pieces can be divided by 100 only when “piece” matches the RFQ unit.
5. Per-kg rates cannot be converted to per-carton rates without a valid SKU-specific weight.
6. FX may use a fixed, clearly disclosed illustrative rate for a demo; its value and date require approval and are not specified here.
7. A simulated outbox is acceptable for distribution; it must not be presented as a delivered email.
8. Any configured qualification requirements and cost basis must be explicit, not inferred from sample answers.
9. OR-Tools is available for future implementation but is not a reason to claim optimization beyond modeled constraints.

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| AI misreads prices, units, or terms | Preserve source, show field-level review, block calculations on unresolved material ambiguity, and test critical fields independently |
| Sparse evidence appears complete | Treat unknown as unknown; distinguish missing, zero, pending, fail, and not applicable |
| Misleading award based on material cost while freight or other terms are unknown | Label the comparison basis; do not call it landed cost; expose excluded costs |
| Model/API outage blocks the workflow | Preserve source and last accepted results; show actionable failure and retry |
| Malicious or manipulative content inside supplier files | Treat document content as untrusted data; do not let it override instructions or invoke arbitrary actions |
| Sensitive files or API keys leak | Keep secrets server-side, validate uploads, use safe storage names, and exclude runtime files from version control |
| Optimizer gives a mathematically valid but commercially invalid result | Validate input constraints, report infeasibility and coverage, and require buyer approval |
| Prototype scope expands into enterprise sourcing software | Keep the first release focused on one RFQ and the stated out-of-scope list |
| Unsupported trust or ROI claims | Report only measured test results and label targets as targets |

## 12. Decisions requiring product-owner review

These are intentionally unresolved; implementation should not silently choose a material commercial policy.

| Decision | Options or question | Suggested default for discussion |
|---|---|---|
| FX rate | Which INR-per-source-currency rate, source, and as-of date should the demo use? | Explicit illustrative fixed rate, visibly labeled and adjustable in a scenario |
| Comparable cost basis | Pre-tax material cost, or landed cost when comparable freight/tax data exists? | Show pre-tax material cost as the consistent baseline; show known extra costs separately |
| Mandatory qualification | Which certifications, questionnaire answers, validity periods, and evidence rules are mandatory? | Must be configured before award comparison; missing evidence remains pending |
| Award objective | Lowest eligible line-by-line cost, one supplier, or a defined combination? | Let buyer choose and label the objective; do not imply an unconstrained split is globally optimal |
| Commercial constraints | Are MOQ, capacity, fixed freight, volume rebates, or supplier-count limits in scope for the first award solver? | Start with line-level allocation and qualification; add only validated constraints |
| RFQ delivery | Simulated outbox only, or real SMTP? | Simulated outbox, clearly labeled |
| AI provider/model | Which model is provisioned and permitted to process synthetic files? | Configurable server-side model setting; verify supported features before build |
| FX and correction authority | Who may accept changed assumptions or corrected source fields? | Single buyer identity in the prototype; record every change |
| Design direction | Brand colors, logo, and any existing product design references? | Use the accessible neutral design system in [DESIGN_SYSTEM.md](./DESIGN_SYSTEM.md) until supplied |

## 13. Release acceptance

The prototype is not considered complete until the release gates in [TEST_PLAN.md](./TEST_PLAN.md) pass against actual runtime extraction and analysis, all required vendor formats are exercised, unresolved issues remain visible, and the demo and exports reconcile. Documentation completion alone does not mean the product requirements are implemented.
