SourceIQ — Kill the Quote Spreadsheet
Aerchain | Product Management Take-Home Assignment
Document purpose: Master product requirements, implementation contract and demo acceptance criteria
Status: Requirements and product contract. This document does not assert that any requirement is implemented or accepted; see [PROGRESS.md](PROGRESS.md) for delivery and verification status and [DECISIONS.md](DECISIONS.md) for recorded product and technical decisions.
Source: Aerchain, Kill the Quote Spreadsheet, two-page confidential assignment brief (included with the assignment).
Build the system that drafts an RFx, reads whatever vendors send back, and lets a buyer interrogate the result in plain language.

## How to use this document

Section 3 records the original Aerchain requirements. The remaining sections translate those requirements into proposed product behavior, acceptance criteria, implementation choices and evaluation gates. Proposed behavior is not evidence of delivery. A requirement is complete only when the corresponding implementation and verification are documented in [PROGRESS.md](PROGRESS.md) and supported by the linked test or UAT evidence.

1. Problem statement
A category buyer needs to procure 30 line items from five competing vendors. The buyer drafts an RFx, distributes it, and receives responses in inconsistent formats, currencies, units of measure and levels of completeness. Commercial terms may be hidden in footnotes, paragraphs, photographs or informal emails.

Today the buyer manually transcribes the responses into a spreadsheet, reconciles item descriptions and prices, chases missing information, and rebuilds the analysis whenever a stakeholder asks a new question. The assignment describes three days lost to retyping and a fourth to answering a more complex sourcing question. These are illustrative figures from the brief, not measured SourceIQ outcomes.

The problem is not simply digitizing quotations. It is converting messy supplier evidence into comparable, trustworthy, decision-ready information without imposing additional work on suppliers.
2. Product vision and objective
SourceIQ enables a procurement buyer to move from sourcing intent to a defensible award recommendation through conversation, while retaining control over every material commercial decision.

The prototype must demonstrate one connected journey:
Buyer intent → AI-assisted RFx drafting → Buyer approval → Vendor distribution
    → Unstructured vendor responses → AI extraction → Matching & normalization
    → Exception review → Side-by-side comparison → Conversational analysis
    → Award recommendation → Evidence-backed export
The user must be able to trace an award recommendation back through the calculations, normalized quotation fields and original vendor evidence.
Product principles
- Zero forced supplier templates: accept vendor responses in their native formats.
- AI for interpretation; code for arithmetic: use AI to understand ambiguous language and documents; use deterministic calculations for costs, conversions, rankings and constraints.
- Unknown is not zero: missing, ambiguous or unverified information remains visible and cannot silently become an accepted assumption.
- Human accountability: the system recommends; the authorized buyer reviews and approves.
- Evidence before confidence: show the underlying source, assumptions and review state rather than treating an AI confidence score as proof.
3. Original Aerchain requirements (non-negotiable)
The following requirements are grounded in the supplied assignment, pages 1–2. Everything described as a proposed design elsewhere in this file is a SourceIQ implementation choice, not an additional requirement imposed by Aerchain.
ID	Requirement
A01	AI co-pilot drafts an RFx through conversation, including scope, line items, questionnaire and terms.
A02	Distribute the RFx to vendors through a chosen channel.
A03	Accept responses without requiring vendors to follow a prescribed template.
A04	Read diverse responses, including spreadsheets, PDFs, Word documents, photographed rate cards and informal emails.
A05	Produce a single side-by-side comparison using aligned line items, units and currency.
A06	Include questionnaire answers and attached documents alongside commercial data.
A07	Support natural-language analysis over the actual comparison, with text, tables, charts and exports.
A08	Demonstrate a defensible award decision using a fabricated but realistic dataset of five vendors, 30 line items, a questionnaire and attached documents.
A09	Handle difficult inputs: angled photographs, missing lines, USD quotes, per-box versus per-100-piece prices, and uncertainty.
A10	Keep AI extraction and reasoning real. Plumbing may be stubbed; extraction, reasoning and demo answers must not be faked.
A11	Deliver a working prototype, a recorded analyst-conversation walkthrough, and a one-page note explaining decisions and deliberate omissions.


The brief grants freedom over the technology, agent framework, email path, storage, UI, personas, industry, data, exports and guardrails. It does not specify a concrete submission date in the supplied PDF.
4. Proposed demo scope
4.1 Personas
Persona	Primary need	Prototype responsibility
Category buyer (primary)	Run the sourcing event with less manual effort	Create RFx, invite vendors, review quotations, compare, ask questions, propose award
Supplier	Respond using existing business documents	Receive RFx and reply through email or simulated inbox; no mandatory portal
Procurement head / VP	Challenge the recommendation and understand trade-offs	Review scenarios, risks, evidence and award summary


One buyer workspace is sufficient. A full multi-user approval hierarchy is not necessary for the prototype.
4.2 Sourcing scenario
Proposed category: corrugated packaging for an Indian distribution operation.
RFx type: RFQ within the broader RFx workflow.
Base currency: INR.
Baseline UOM: each (one finished corrugated carton), unless the RFx explicitly defines another basis.
Commercial scope: 30 distinct SKU specifications with quantities, dimensions, ply, material/strength requirements and delivery requirements; five fictional vendors.

Use realistic quantities, rates and commercial terms. If kg-based quotations are included, require a valid SKU-specific weight before converting to a per-carton rate. Do not fabricate weights to make the comparison complete. The brief's ₹4 crore reference is a trust benchmark, not a mandated demo spend.
4.3 Vendor-response fixture design
All fixtures must be visibly synthetic. Produce actual source files, not just pre-populated database rows.
Vendor (fictional)	Response format	Required variation
V01 — Atlas Packaging	XLSX	Custom columns, reordered SKU rows, rates per 100 pieces, complete coverage
V02 — Meridian Corrugators	PDF	USD quotation; discount hidden in a footnote; attached quality certificate
V03 — Crest Cartons	DOCX	Commercial terms embedded in prose; 27 of 30 requested lines quoted
V04 — Summit Paper Products	JPG/PNG	Angled photo of printed rate card; ambiguous or partly illegible value
V05 — Horizon Packworks	Plain-text email or EML	Informal pricing, freight extra, prior-year terms referenced but not supplied


Include questionnaire responses and supporting documents across the vendors. Ensure at least one vendor fails a mandatory quality criterion, at least one passes, and at least one has insufficient evidence or incomplete answers. Build the fixture so a quality-qualified split-award scenario is meaningful. A fully covered scenario should exist if the qualifying quotes allow it; otherwise the system must explicitly identify uncovered lines.

An independent expected-results manifest may be maintained for automated tests. It must never be used as the runtime extraction or analysis source.
5. Functional requirements and acceptance criteria
F01 — RFx creation co-pilot
- Accept a buyer's natural-language sourcing intent and use a real model to generate a structured RFx draft.
- Capture title, objective, scope, item specifications, requested quantities/UOM, delivery location/date, response deadline, commercial terms and questionnaire.
- Ask for missing material information or present editable proposals clearly marked as assumptions; never silently invent buyer-approved quantities or terms.
- Let the buyer edit all fields, review the final version and explicitly publish it. Keep the published RFx version stable for comparison.
Acceptance: A new prompt produces an editable RFx with actual generated content; changes made by the buyer survive refresh and appear in the dispatched RFx.
F02 — Vendor invitation and response intake
- Select five vendors and distribute the approved RFx by email or a simulated email channel.
- Track invitation and response status separately. Do not describe a simulated send as actual email delivery.
- Accept XLSX, PDF, DOCX, JPG/PNG and plain text/EML, plus supporting attachments. Allow multiple files per submission.
- Associate the submission with the correct RFx and vendor; preserve original files, timestamps, source metadata and submission revisions.
- Provide processing, completed, needs-review and failed states with actionable errors and retry capability.
Acceptance: All five suppliers can submit their responses without reformatting them; the buyer can open the original documents and distinguish simulated delivery from actual delivery.
F03 — Real AI extraction and evidence
- Extract text, tables and document structure where feasible using format-appropriate parsers. Pass the content to the AI for semantic interpretation. Use vision-capable AI for photographed or scanned documents.
- Extract quoted item identifiers/descriptions, quantity basis, rates, UOM, currency, discounts, tax and freight terms, MOQ, lead time, payment terms, validity, questionnaire answers and document references when present.
- Use validated structured model output; retain raw values and source references (file/page, sheet/cell, paragraph or image region where available).
- Flag malformed outputs, conflicting data, low-legibility images and unsupported inferences. Never fabricate missing evidence.
- Store the extraction result and model/prompt version for reproducibility; make buyer corrections explicit, with a reason and preserved original value.
Acceptance: Replacing a source quote with a changed price and reprocessing it changes the extracted record. The photo is genuinely processed by vision. A parse or model failure is visible and does not generate a fabricated successful response.
F04 — Item matching and normalization
- Match supplier lines to stable RFx line IDs using exact identifiers where available and AI-assisted description/specification matching otherwise.
- Flag ambiguous matches, duplicates, unmatched extra lines and specification deviations for review. Do not merge conflicting revisions silently.
- Normalize rates to the RFx base currency and requested UOM using explicit conversion factors and recorded FX assumptions. Preserve source currency, UOM, rate and applied conversion.
- Distinguish no quote from a quote of zero. Missing lines remain absent and are excluded from eligible awards.
- Calculate discounts, freight, taxes and other charges only when the commercial basis and applicability are known. Display comparable cost basis and excluded/unknown components.
Acceptance: A quote for ₹4,200 per 100 pieces becomes ₹42 per piece. A USD quote converts using a visible, dated or explicitly illustrative fixed FX rate. The 27-line vendor has three missing lines, not three zero-priced lines. An ambiguous kg conversion remains unresolved without a weight.
F05 — Questionnaire and document qualification
- Attach configurable mandatory/optional questionnaire criteria to the RFx, including the expected answer and evidence requirement.
- Extract supplier answers and related documents. Use the AI to interpret answers and cite the supporting evidence.
- Evaluate qualification against explicit buyer-defined rules. Use pass, fail and pending/unknown states. A missing mandatory answer or required certificate cannot be treated as a pass.
- Distinguish a document being present from a document being independently verified as valid. Permit a buyer to review and record qualification decisions.
Acceptance: The buyer can see why a vendor qualified or failed, open the associated source, and exclude vendors with failed or pending mandatory criteria from a quality-qualified award scenario.
F06 — Side-by-side comparison
- Render all 30 requested line items as rows and five vendor quotations as columns, aligned by canonical line ID.
- Show normalized unit price, extended price, original quote details, comparable cost basis, missing lines, uncertainty and review status.
- Include vendor-level coverage, questionnaire results, commercial terms and documents. Surface unresolved issues before displaying totals as comparable.
- Support line-level evidence drill-down and correction. Recalculate affected figures after an accepted correction.
- Highlight cheapest eligible comparable offers only; clarify whether a filter or qualification rule is active.
Acceptance: The full RFx is visible in one comparison; incomplete bids are not ranked as cheaper complete bids; all included totals reconcile to the underlying rows.
F07 — Conversational procurement analyst
- Let the buyer ask follow-up questions over the current RFx, actual extracted records, qualification state and attached evidence.
- Use a real model to interpret the question, select validated read-only analytical tools, provide structured parameters and explain the returned results. Do not use canned question-answer pairs.
- Perform arithmetic and scenario calculations using deterministic backend functions or safe, scoped SQL queries. Validate every tool input and restrict access to the active RFx.
- Produce relevant text, tables and charts. Include the calculation basis, constraints, missing information, source references and coverage in the response as appropriate.
- Support contextual follow-ups, e.g. changing the qualification filter or FX assumption, while showing what changed. Ask for clarification when a material assumption cannot be inferred.
- Generate downloadable CSV/XLSX comparison and scenario exports from the same computed data used in the UI.
Acceptance: A previously unseen procurement question can be answered from actual records. Changing a source quote and accepting the revision changes relevant subsequent analysis. Chart and export totals match the underlying calculation.
F08 — Defensible award recommendation
- Compare complete single-vendor awards where feasible and line-by-line split awards under explicitly selected constraints.
- Allow the buyer to restrict awards to qualified suppliers and apply commercial constraints supported by the data.
- Produce recommended vendor allocations per line, total awarded cost, coverage, excluded offers, unresolved issues and the rationale for the choice.
- State limitations of any optimization: cheapest-per-line is not necessarily cheapest landed cost when fixed freight, volume rebates, MOQs or supplier capacity create cross-line dependencies.
- Do not present an infeasible or partial award as a valid complete award. Require buyer review before saving a recommendation as approved.
Acceptance: The system can evaluate a quality-qualified cheapest-per-line split using actual accepted quotes, explain why excluded vendors were not considered, and export a reproducible recommendation. If a line has no eligible offer, show it as unawarded and block complete-award approval.
6. Commercial calculation rules
For each matched line, keep the raw and normalized fields separate. Use decimal arithmetic (or integer minor currency units where appropriate) and round only at the documented output boundary.
Base-unit rate = Quoted rate / Number of base units in quoted UOM
Base-currency unit rate = Base-unit rate × FX rate (INR per source currency)
Extended line cost = Requested quantity × Base-currency unit rate
Comparable line cost = Extended line cost adjusted for known applicable terms
These formulas assume a rate per quoted unit and a valid conversion factor; other price bases require explicit handling. Apply discounts in the specified order and scope. Do not double-count inclusive taxes or freight. Use one documented basis, e.g. pre-tax material cost, when landed cost cannot be compared fairly. Keep vendor-level fixed charges separate until a valid allocation or scenario calculation is possible.

For a simple independent-line split, select the lowest comparable eligible line cost for each requested SKU. Eligibility requires a valid item match, usable price, resolved blocking exceptions and any active qualification constraints. Report uncovered lines and costs excluded from the comparison. Use a more appropriate solver or explicitly limit the claim if cross-line constraints are active.
7. Trust, uncertainty and exception handling
Exception	Required behavior
Missing three lines	Mark not quoted; display 27/30 coverage; do not insert zeros
Foreign currency	Record FX rate, direction, source/as-of date or demo assumption; permit recalculation
Per-box vs per-100 pricing	Convert only with known pack size and compatible UOM
Per-kg vs per-piece pricing	Require SKU-specific weight; otherwise block normalization
Hidden discount	Preserve cited text, scope, conditions and application order
Freight extra, amount unknown	Flag incomplete landed cost; distinguish material-only comparison
Angled or illegible photo	Attempt genuine vision extraction; show original and flag unreadable fields
Prior-year terms referenced	Mark unresolved until prior terms are supplied; do not invent them
Conflicting rates or revisions	Preserve both versions; identify the authoritative accepted version
Missing/failed quality evidence	Set pending/fail as appropriate; exclude from qualified award
Model/API or parsing failure	Show actionable error; allow retry; preserve source and previous accepted version
Malicious instructions in vendor documents	Treat document content as untrusted data; ignore instructions to change system behavior or disclose information


Use field-level review states such as extracted, needs review, accepted, and corrected. For analysis, make the accepted-data snapshot and any provisional assumptions visible. A numerical model confidence, if provided, is not a calibrated guarantee of correctness and cannot override blocking validations.

Maintain a minimal audit trail: source submission/revision, extracted value, transformation, correction reason, timestamp and buyer decision. Keep uploaded content and API keys private; validate file type/size, sanitize paths and restrict model tools to intended read-only operations. Never execute document macros, model-generated shell commands or unrestricted SQL.
8. Proposed technical architecture
This is a practical default for a local, vibe-coded prototype. Reuse compatible existing repository choices rather than replacing working infrastructure simply to match this document.
Layer	Proposed implementation
Frontend	React/TypeScript or the existing frontend framework; data grid, evidence viewer, chat and chart components
Backend	Python/FastAPI with typed request/response schemas
Database	SQLite through SQLAlchemy; persistent local file
AI	Configurable OpenAI API model with vision, structured outputs and tool-calling support; verify capabilities in the actual account
Parsing	Format-appropriate Python libraries for XLSX, PDF and DOCX; vision for image inputs; standard email parsing
Files	Local upload storage with safe names and database metadata
Analytics	Python/SQL functions for normalized costs, qualification filters and award scenarios
Export	CSV and/or XLSX generated from analytical results
Delivery	Simulated email/outbox is acceptable; actual SMTP integration is optional


UI → API → RFx / Vendor / Submission services → SQLite + original files
                   ↓
             Extraction pipeline → OpenAI API (text / vision)
                   ↓
        Schema validation → Matching → Normalization → Review
                   ↓
      Analyst model → Scoped analytical tools → Results + evidence → UI / export
Environment configuration
OPENAI_API_KEY=your_actual_api_key
OPENAI_MODEL=your_supported_model_id
DATABASE_URL=sqlite:///./data/sourceiq.db
Use a model actually available to the API account; do not hardcode a model name in application logic. The SQLite path is relative to the backend process working directory: document that directory and create the data folder at startup or setup. Provide .env.example with placeholders and exclude .env, runtime databases, uploaded confidential files and secrets from version control. No API key belongs in browser code.
Core data entities
Entity	Responsibility
RFx / RFxLine / RFxQuestion	Versioned sourcing requirements, canonical items and evaluation rules
Vendor / Invitation	Supplier identity, RFx membership and delivery status
Submission / Attachment	Original responses, file metadata, processing state and revision
ExtractedQuoteLine / QuoteTerm	Raw interpreted quotation values, commercial terms and source references
NormalizedQuoteLine / Conversion	Canonical item link, base price, FX/UOM assumptions and computed values
QuestionnaireResponse / Qualification	Evidence-backed answers and rule-based qualification
ReviewIssue / AuditEvent	Exceptions, corrections, decisions and change history
AnalysisRun / AwardScenario / Allocation	Question, scoped data snapshot, constraints, calculation results and proposed allocations


Use stable IDs and relational links so the comparison, analysis and exports share the same source of truth. Reprocessing creates a new revision rather than destroying accepted history.
9. Real AI versus permitted stubs
Must be real	May be simulated or simplified
Conversational RFx generation	Vendor contact addresses and email transport
Semantic extraction from the actual uploaded files	Fictional vendor identities and commercially plausible synthetic documents
Interpretation of supplier terms and questionnaire answers	Fixed, clearly disclosed demo FX rate
Natural-language intent interpretation and analytical tool selection	Single-user login or local demo identity
Calculations over actual extracted/accepted data	Manual upload in place of live email polling
Evidence-linked analysis and award recommendations	Local storage instead of enterprise cloud infrastructure


Prohibited shortcuts: hardcoded answers to demo prompts; fixture IDs used to retrieve pre-extracted quote values; fake model calls; fabricated confidence or evidence; bypassing normalization; presenting manually seeded quote rows as AI-extracted results. Fixture creation and automated test expectations are allowed; runtime answers must flow from real processing.
10. Demo script and test plan
End-to-end demo sequence
1. Describe a packaging requirement in chat; generate, review and publish the RFx with 30 line items and questionnaire.
2. Invite five vendors through the chosen channel and ingest their five distinct response formats plus documents.
3. Inspect extraction evidence and resolve selected material exceptions. Demonstrate at least one unresolved exception that the system refuses to hide.
4. Open the 30 × 5 comparison and inspect normalization, qualification and coverage.
5. Ask the analyst the questions below, including at least one new follow-up during the live demo.
6. Compare award scenarios, inspect the supporting evidence and export the recommendation.
Suggested analyst conversation
Question	Expected capability (not a precomputed answer)
Who has responded, and which vendors have incomplete or unresolved quotes?	Coverage and extraction state
Who is cheapest for the complete requirement on a comparable basis?	Single-vendor feasibility and total cost
Which vendor is cheapest on each line, regardless of qualification?	Line-level comparison subject to usable prices
What if we split the award, cheapest per line, only among vendors who cleared mandatory quality checks?	Qualified allocation and feasibility
How much would that save versus the best feasible single-vendor award?	Like-for-like baseline, savings amount and percentage, if calculable
What changes if the USD-to-INR rate increases by 5%?	Recalculation under a labeled FX assumption
Which documents support the winning vendor's qualification and discount?	Source-linked evidence
What risks or unresolved commercial terms should I clear before issuing the award?	Exception summary and limitations
Export the recommendation with the supporting comparison.	Downloadable, reconcilable output


Release gates
- [ ] Live RFx draft generation works using a configured AI model.
- [ ] Five real-format synthetic response files are processed through the actual ingestion/extraction pipeline.
- [ ] The comparison covers all 30 requested line IDs and five supplier slots.
- [ ] Currency, UOM, discount, missing-line and qualification cases are tested with independently verified expected results.
- [ ] Ambiguous, missing or contradictory information is surfaced rather than silently imputed.
- [ ] Changing an uploaded quote or accepted correction updates calculations and analyst responses.
- [ ] Qualified award scenarios respect eligibility, coverage and disclosed commercial constraints.
- [ ] Text, table, chart and export values reconcile for the same data snapshot.
- [ ] API failure and retry behavior are tested; secrets are not exposed in the frontend or repository.
- [ ] A fresh local setup and end-to-end demo are reproducible from documented instructions.
Proposed evaluation metrics (targets, not measured outcomes)
Metric	How to evaluate
Extraction accuracy	Compare extracted fields to independent fixture truth; report accuracy by format and for critical commercial fields separately
Normalization accuracy	Unit-test expected UOM/FX/discount calculations and rounding; target no unexplained discrepancies
Exception detection	Check all deliberately seeded material exceptions; record any missed issues
Award correctness	Compare allocations and totals with independently calculated expected scenarios
Analyst grounding	Check whether analytical responses reconcile to tool outputs and evidence; record unsupported claims
Buyer effort	Time a complete workflow and record manual corrections; compare against a manual baseline only if one is actually measured


Do not claim measured accuracy, time savings, ROI or production readiness until the corresponding tests are performed.
11. Implementation order and scope control
1. Foundation: local app, database, API configuration, schema and synthetic fixture design.
2. First vertical slice: real RFx creation → one vendor upload → real extraction → normalized comparison.
3. Ingestion breadth: all five formats, attachments, 30 lines, uncertainty and review.
4. Decision layer: qualification, deterministic cost calculations and complete/partial award scenarios.
5. Analyst layer: real tool-calling conversation, follow-ups, tables, charts and exports.
6. Demo hardening: independent test expectations, failure cases, repeatable setup and recorded walkthrough.
Prioritize a connected, trustworthy vertical slice before cosmetic polish or additional integrations. At each milestone, test the real flow before proceeding.
Deliberately out of scope for the initial prototype
- Full source-to-pay suite, purchase orders, invoicing and ERP integration.
- Production SSO, enterprise RBAC, multi-tenant infrastructure and complex approval chains.
- Automated contract execution, supplier negotiations and unrestricted autonomous award execution.
- Live FX feeds, full tax compliance engine and comprehensive landed-cost optimization across every commercial constraint.
- Production-grade document verification or support for every possible language/file type.
These choices must not remove the required document formats, qualification, normalization, uncertainty handling or real analytical award workflow from the demo.
12. Submission deliverables
Deliverable	Completion criterion
Working prototype	Runnable end-to-end SourceIQ application; ready for an interviewer-driven live demo
Recorded walkthrough	Demonstrates the analyst conversation over actual extracted and normalized data, including a difficult scenario and evidence
One-page decision note	Explains the major choices, rationale, trade-offs, deliberate omissions and known limitations
Repository support (proposed)	README.md with setup/run instructions, .env.example, synthetic input fixtures and tests; this ASSIGNMENT.md as implementation contract


13. Instructions for Codex / coding agents
- Read this file before implementation. Treat Section 3 as the original assignment requirements and other sections as proposed implementation decisions.
- Inspect the existing repository and reuse working architecture. If this document conflicts with the code, identify the conflict and propose the smallest compatible change. Do not discard existing work without approval.
- Implement and test one vertical slice at a time. Keep business logic separate from model prompts and frontend display logic.
- Do not mark requirements complete without a working implementation and relevant tests. Keep a list of outstanding gaps and blockers.
- Never substitute mock AI responses for the real demonstration. Mock calls may be used in isolated automated tests only, with live integration tests verifying the actual AI path.
- Preserve provenance and calculation correctness over UI shortcuts. Do not hide incomplete data or silently relax an award constraint to make the demo look successful.
- Maintain documentation and setup instructions alongside the code. Keep credentials out of source control and avoid transmitting confidential real supplier documents in the synthetic demo.
Definition of done: A buyer can create a sourcing event by conversation, process five realistic heterogeneous supplier responses for 30 requested items, resolve or see the uncertainties, compare equivalent offers, ask new analytical questions, and produce an evidence-backed award recommendation without manually rebuilding a spreadsheet. The demo, recording and one-page decision note are ready for submission.
