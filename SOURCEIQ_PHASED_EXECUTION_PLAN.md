# SourceIQ — Phased Execution Plan

> **AI-native strategic sourcing workspace | From requirement to award**
>
> Repository execution guide for product, engineering, AI, design and QA contributors.

| Document control | Details |
|---|---|
| Version | 1.0 — 02 December 2026 |
| Product | SourceIQ |
| Initiative | Aerchain product take-home assignment — *Kill the Quote Spreadsheet* |
| Document owner | Product Owner (assign in GitHub) |
| Intended location | `docs/PHASED_EXECUTION_PLAN.md` |
| Status | Proposed execution baseline; reconcile with the actual repository before assigning work |
| Development environment | Existing Codex workspace; frontend development port `5174` |
| Current progress | Phases 1–5 and 7B reported complete; Phase 6 and 7A are prerequisite milestones whose exit evidence must be checked; 7C–15 not independently verified |
| Confidentiality | Internal collaborator use; keep the repository private unless publication is authorized |

## Table of contents

- [1. Product mandate and scope](#1-product-mandate-and-scope)
- [2. Architecture and shared contracts](#2-architecture-and-shared-contracts)
- [3. Roadmap and dependency map](#3-roadmap-and-dependency-map)
- [4. Collaboration and engineering operating model](#4-collaboration-and-engineering-operating-model)
- [5. Detailed phased execution plan](#5-detailed-phased-execution-plan)
- [6. Cross-cutting procurement and AI guardrails](#6-cross-cutting-procurement-and-ai-guardrails)
- [7. Evaluation strategy and release gates](#7-evaluation-strategy-and-release-gates)
- [8. Parallel execution and work allocation](#8-parallel-execution-and-work-allocation)
- [9. Demo and submission checklist](#9-demo-and-submission-checklist)
- [10. Risk register and open decisions](#10-risk-register-and-open-decisions)
- [11. GitHub issue and handoff templates](#11-github-issue-and-handoff-templates)

---

## 1. Product mandate and scope

### 1.1 Problem statement

Category buyers receive vendor quotations in incompatible formats, with inconsistent specifications, currencies, units, pricing conditions and quality documentation. They spend days manually transcribing and reconciling those responses before they can evaluate sourcing scenarios. A change in management's question often requires rebuilding the comparison.

SourceIQ should eliminate repetitive transcription and spreadsheet rework while preserving the buyer's control over commercial and supplier qualification decisions.

### 1.2 Assignment requirements versus design choices

The assignment requires one working end-to-end flow: conversational RFx drafting (scope, line items, questionnaire, terms), distribution to suppliers, ingestion of flexible responses, standardized side-by-side comparison, and natural-language analysis with text, tables, charts and exports leading to a defensible award decision. The demo must include **five suppliers, 30 line items, a questionnaire and supporting documents**. Simulated communication infrastructure is allowed; extraction, reasoning and answers must be genuine. The evaluator emphasizes difficult inputs, uncertainty, trust, and defensible product choices.

The required submission is a working prototype ready for a live, evaluator-driven demo, a recorded walkthrough of the analyst conversation, and a one-page decision note explaining choices and deliberate exclusions. These requirements are derived from the supplied assignment, pp. 1–2. The assignment is marked confidential; do not publish the original brief without authorization.

The following are **SourceIQ design decisions**, not external requirements:

- Corrugated packaging for a fictional e-commerce company; desktop-first buyer workspace.
- Annual sourcing event around INR 4 crore, 15 questionnaire questions, synthetic suppliers, historical records and commercial documents.
- Simulated email as the distribution channel; flexible manual response upload as an alternative.
- Modular Python backend, typed React frontend, configurable AI runtime, deterministic normalization and optimization.
- Whole-line award to one supplier per SKU for MVP; no within-SKU quantity splitting unless explicitly extended.
- Excel export and buyer-approved award recommendation, not automatic PO execution.

### 1.3 Personas and jobs to be done

| Persona | Primary job | Success condition |
|---|---|---|
| Category buyer | Create RFx, gather quotes, reconcile exceptions, compare offers | A complete, auditable comparison without manually retyping supplier responses |
| Procurement head / VP | Ask questions, evaluate trade-offs, approve recommendation | Reproducible answers and a defensible award, with assumptions and exclusions visible |
| Supplier (external) | Receive requirements and respond in existing format | No mandatory portal, template or change to normal submission behaviour |
| Quality reviewer (optional demo role) | Review questionnaire, certificates and technical claims | Qualification follows the published policy and documented evidence |

### 1.4 End-to-end journey

```mermaid
flowchart LR
    A[Buyer describes requirements] --> B[AI RFx draft and buyer review]
    B --> C[Publish version and invite suppliers]
    C --> D[Receive email and attachments]
    D --> E[Real AI extraction with source evidence]
    E --> F[Map, normalize and reconcile]
    F --> G[Resolve critical exceptions and qualify suppliers]
    G --> H[Side-by-side comparison]
    H --> I[AI analyst calls real tools]
    I --> J[Calculate award scenarios]
    J --> K[Buyer review and export]
    K --> L[Defensible recommendation]
    G -->|Clarification or revised quote| D
```

### 1.5 Success metrics

| Metric | Definition | Intended outcome |
|---|---|---|
| North Star | Median elapsed time from response availability to verified award-ready comparison, including human review | Reduce against a measured manual baseline |
| Straight-through extraction | Correct, evidence-checked expected fields requiring no buyer correction / expected extractable fields | Increase without sacrificing critical accuracy |
| Critical error escape rate | Incorrect critical observations accepted without an exception / critical observations assessed | Zero on the release evaluation set; not a guarantee in production |
| Review burden | Number of unique actionable exceptions and minutes of buyer intervention per event | Reduce while keeping material uncertainty visible |
| Analytical correctness | Correct, reproducible answers / evaluated questions | Increase; report unsupported questions separately |
| Award validity | Approved scenarios meeting every enforced constraint / approved scenarios | 100% on release tests |

No time saving, accuracy, cost or business impact should be presented as measured until a test or evaluation has actually been performed.

### 1.6 MVP scope and exclusions

| Priority | Scope |
|---|---|
| P0 — required | RFx co-pilot, invitations, five raw quotation formats, real extraction, field evidence, mapping, normalization, exceptions, qualification, 30×5 comparison, questionnaire/documents, real analyst, award optimization, export, end-to-end evaluation |
| P1 — useful if time permits | Better visual review, constrained scenario enhancements, advanced supplier clarification workflow, detailed latency/cost dashboard, hosted demo |
| P2 — deliberately deferred | Real SMTP/ERP integration, SSO, multi-tenant isolation, vendor portal, live FX feeds, POs, invoice reconciliation, payments, auctioning, complex approval hierarchy, mobile app, independently authenticated certificates |

P0 includes basic trust controls from the first extraction implementation, not just in Phase 12. Conditional discounts must either be modelled correctly or explicitly excluded from a scenario; never silently applied.

---

## 2. Architecture and shared contracts

### 2.1 Proposed stack — existing repository takes precedence

| Layer | Proposed implementation |
|---|---|
| Development | VS Code / Codex, Git and GitHub |
| Frontend | React, TypeScript, Vite, Tailwind CSS, existing component system; TanStack Table and Recharts where useful |
| Backend | Python, FastAPI, Pydantic, SQLModel or existing ORM |
| Data | SQLite for local prototype; persistent storage for any hosted version |
| Document storage | Local immutable files, IDs and hashes; optional persistent object store for deployment |
| AI | Existing OpenAI provider; Responses API with structured outputs and controlled function calling |
| Document parsing | OpenPyXL, PyMuPDF, python-docx, Pillow/OpenCV, Python email parser, as applicable |
| Calculation | Decimal arithmetic and explicit rounding policy |
| Optimization | OR-Tools or verified equivalent deterministic solver |
| Tests | Pytest, frontend build/type checks, Playwright or existing browser test framework |

Do not introduce new infrastructure, change framework versions, or rewrite existing modules merely to conform to this proposal. The actual codebase is authoritative for implementation details. Use the existing frontend port `5174`; confirm actual backend port and API prefix in configuration. Codex's coding model is distinct from SourceIQ's runtime AI model; runtime credentials, model IDs and capability checks belong to the application configuration.

```mermaid
flowchart TB
    UI[React procurement workspace] --> API[FastAPI application]
    API --> RFX[RFx and supplier services]
    API --> IN[Response inbox and processing jobs]
    IN --> PARSE[Format-specific parsers]
    PARSE --> AI[Shared AI extraction provider]
    AI --> EV[Schema and evidence validation]
    EV --> REC[Reconciliation and exception service]
    REC --> NORM[Mapping and commercial normalization]
    NORM --> COMP[Comparison read model]
    API --> ANALYST[AI analyst orchestration]
    ANALYST --> TOOLS[Typed read and calculation tools]
    TOOLS --> COMP
    TOOLS --> OPT[Deterministic award solver]
    OPT --> EXP[Scenario and export service]
    RFX --> DB[(Structured database)]
    REC --> DB
    NORM --> DB
    OPT --> DB
    IN --> FILES[(Immutable document storage)]
```

### 2.2 Canonical entities and ownership boundaries

These are logical entities; map them to existing models rather than creating duplicate tables.

| Entity / aggregate | Key contents | Primary producing phase |
|---|---|---|
| RFx event and published revision | Scope, dates, currency, requirements, terms, policy version | 4–6 |
| RFx line and questionnaire question | Stable IDs, specification, annual quantity, delivery scope; question rules and evidence requirements | 4–5 |
| Supplier and invitation | Stable supplier identity, published RFx version, participation | 4, 6 |
| Response / quotation revision | Email text, attachment relationships, supplier, RFx version, received time, commercial precedence | 6 |
| Source document / parsed content | Hash, immutable original, format, source identifiers, parser version | 6–7 |
| Extraction run / job | Document revision, model and prompt version, lifecycle, errors, usage, timing | 7A |
| Raw observation | Original value, field type, scope, unit, currency, source reference, uncertainty | 7 |
| Source evidence | Page/cell/paragraph/image/message reference, excerpt, validation status | 7 |
| Reconciliation finding | Conflicts, candidate supersession, historical reference, claim-evidence relationship | 7F–7G |
| Mapping and normalized quote | RFx line ID, mapping state, source links, price basis, conversion factors, cost components, comparability | 8 |
| Validation exception / resolution | Issue type, impact, linked fields, status, decision, actor, reason, timestamp | 7–8 |
| Criterion result / supplier eligibility | Policy version, evaluation date, mandatory criteria, pass/fail/pending, evidence | 8 |
| Comparison read model | Event/version, supplier-line grid, status, qualified flag, original and normalized values | 9 |
| Analyst query / tool result | Question, validated arguments, data snapshot, structured answer, warnings, source references | 10 |
| Award scenario / allocation | Input snapshot, objective, constraints, solver status, line allocation, costs, savings | 11 |
| Audit and export | Changes, approvals, version references, export metadata | All, consolidated in 12 |

### 2.3 Shared integration contracts

- **Phase 6 → 7:** response ID, supplier ID, RFx revision ID, raw email body, document IDs/hashes, original accessible source, response revision and processing status.
- **Phase 7 → 8:** immutable extracted observations and evidence; scope and original units; pricing rules, discounts and conditions; candidate mapping references; historical candidates; questionnaire answers and documentary facts; reconciliation findings and exceptions.
- **Phase 8 → 9/10/11:** confirmed RFx-item mapping, versioned normalized cost components, coverage, eligibility, comparable status, applicable restrictions, unresolved exceptions and exact source lineage.
- **Phase 10 → 11:** typed scenario request: event/version, objective, eligibility policy, capacity and concentration bounds, allowed suppliers, delivery/lead-time constraints, budget and FX scenario. Reject unsupported constraints explicitly.
- **Phase 11 → 12:** immutable scenario snapshot with solver status, allocation, full cost basis, excluded offers, assumptions, unresolved issues, approval state and data-version fingerprint.

Keep extraction output backwards-compatible across formats. Use schema versions and migration tests for changes. IDs and references must be checked server-side; do not trust supplier or browser input to establish identity. Use money as exact decimals or appropriately scaled integers, never ambiguous floating-point totals.

### 2.4 State models

| State family | Minimum states / distinctions |
|---|---|
| RFx lifecycle | Draft → published/open → closed/evaluation → award recommendation approved; amendments create revisions |
| Invitation/participation | Invited, acknowledged, responded, declined; dispatch simulation is explicit |
| Processing | Received, queued, processing, extracted, partial, failed |
| Field/evidence | Extracted, evidence checked, review required, missing, unreadable, conflicting, buyer verified, rejected |
| Mapping/comparability | Unmapped, ambiguous, mapped; comparable, conditional, blocked, not quoted |
| Eligibility | Qualified, pending, disqualified under an explicit policy |
| Scenario | Draft/calculated, optimal or feasible, infeasible or unknown/incomplete, stale, approved |

These are separate dimensions, not one status column. Extracted does not mean validated; evidence checked does not mean buyer verified; quote received does not mean qualified. Missing and zero are not equivalent.

---

## 3. Roadmap and dependency map

**Status key:** `Reported` = user-reported completion, not independently verified; `Check` = prerequisite or status unknown; `Next` = planned immediate task; `Planned` = not verified. No collaborator is assigned until the team confirms ownership.

| Phase | Workstream | Priority | Dependency / entry gate | Status as of 02 Dec |
|---|---|---|---|---|
| 1 | Development environment | P0 | — | Reported |
| 2 | Product documentation and planning | P0 | 1 | Reported |
| 3 | Application foundation | P0 | 1–2 | Reported |
| 4 | Data model and synthetic source fixtures | P0 | 2–3 | Reported |
| 5 | Conversational RFx co-pilot | P0 | 3–4 | Reported |
| 6 | Distribution and response inbox | P0 | 5 | Check |
| 7A | Shared document intelligence foundation | P0 | 6 | Check |
| 7B | Excel extraction | P0 | 7A | Reported |
| 7C | PDF extraction | P0 | 7A–7B baseline | Next |
| 7D | Word extraction | P0 | 7A–7B baseline | Planned |
| 7E | Image extraction | P0 | 7A–7B baseline | Planned |
| 7F | Email and historical context | P0 | 6, 7A; other format contracts | Planned |
| 7G | Questionnaire, documents and reconciliation | P0 | 7B–7F integrated | Planned |
| 7 Exit | Consolidated AI evaluation | P0 | 7A–7G | Planned |
| 8 | Mapping, normalization, validation, eligibility | P0 | 7 Exit | Planned |
| 9 | Techno-commercial comparison | P0 | 8 | Planned |
| 10 | Conversational procurement analyst | P0 | 8–9; 11 for scenario tool | Planned |
| 11 | Sourcing optimization | P0 | 8; compatible 10 tool contract | Planned |
| 12 | Exports and trust controls | P0 | 8–11 | Planned |
| 13 | Integrated QA and AI evaluations | P0 | 1–12 | Planned |
| 14 | Final UX refinement | P0 usability / P1 polish | 9–13 | Planned |
| 15 | Release, demo and submission | P0 | 13–14 | Planned |

```mermaid
flowchart TD
    P1[1 Setup] --> P2[2 Planning]
    P2 --> P3[3 Foundation]
    P3 --> P4[4 Dataset]
    P4 --> P5[5 RFx co-pilot]
    P5 --> P6[6 Distribution and inbox]
    P6 --> A[7A Extraction core]
    A --> B[7B Excel baseline]
    B --> C[7C PDF]
    B --> D[7D Word]
    B --> E[7E Image]
    B --> F[7F Email and history]
    C --> G[7G Questionnaire and reconciliation]
    D --> G
    E --> G
    F --> G
    G --> X[7 Exit audit]
    X --> P8[8 Normalize and qualify]
    P8 --> P9[9 Comparison]
    P8 --> P11[11 Award solver]
    P9 --> P10[10 Analyst]
    P11 --> P10I[Analyst-solver integration]
    P10 --> P10I
    P10I --> P12[12 Export and trust gate]
    P12 --> P13[13 QA]
    P13 --> P14[14 UX]
    P14 --> P15[15 Release and submission]
```

The numbering is the product roadmap, not a requirement that every contributor work serially. Phase 11 can be implemented in parallel with 9–10 after the Phase 8 data contract is stable. Phase 10 is not fully complete until its award tool is connected to the real solver. Trust and tests are developed in every phase.

---

## 4. Collaboration and engineering operating model

### 4.1 Roles (suggested, not assigned)

| Role | Responsibility |
|---|---|
| Product Owner / Procurement SME (PO) | Scope, priority, acceptance, buyer policy, commercial correctness, decision register |
| Technical Lead (TL) | Architecture, integration contracts, migrations, code review and merge readiness |
| Backend Engineer (BE) | Domain services, APIs, persistence, normalization and jobs |
| AI Engineer (AI) | Parsing, model integration, structured extraction, evidence, analyst orchestration and evaluations |
| Frontend / UX Engineer (FE) | Buyer workflows, accessible tables, source preview, exception handling and charts |
| QA / Evaluation Engineer (QA) | Independent fixtures, regression, live model tests, defect triage and evidence of release readiness |
| Release Owner (REL) | Environment, deployment, reproducibility, demo reset and submission package |

One contributor can perform multiple roles, but an independent reviewer should validate financial rules and AI evaluation where practicable. The PO owns final scope and award policy; TL owns shared contracts. Do not infer collaborator identities or availability.

### 4.2 Repository workflow

1. Inspect `AGENTS.md`, current README, build plan and relevant domain documentation. Run baseline tests before changing shared code.
2. Open or claim one GitHub issue using the work-package ID in Section 5. Assign owner and reviewer, dependency, priority and acceptance checks. Use labels such as `phase:7c`, `area:ai`, `priority:p0`, `blocked`, `needs-review`.
3. Branch from the team's agreed integration branch: `feat/p7c-pdf-evidence`, `fix/p8-unit-conversion`, `test/p7e-image-eval`. Keep changes scoped; no unsolicited rewrites.
4. Implement, run focused tests, capture actual outputs, review diff for secrets, and open a PR linking the issue. Include migration and rollback notes if applicable.
5. Require relevant peer review, resolve critical/high defects, and merge only when checks pass. Protect the main branch when possible. Do not reset a shared database or force-push without coordination.
6. Update this plan/status, the repository's `BUILD_PLAN.md`, decision register and phase report in the PR. A phase is complete only after the exit gate passes, not merely when code is generated.

### 4.3 Source control and shared files

- Keep the existing code structure; proposed documentation paths can be adapted if equivalent files already exist.
- `AGENTS.md`: persistent repository instructions; `README.md`: verified run instructions; `docs/PRD.md`, `DATA_MODEL.md`, `BUSINESS_RULES.md`, `AI_WORKFLOWS.md`, `EXTRACTION_SCHEMA.md`: canonical contracts; `PRODUCT_DECISIONS.md`: trade-offs; `BUILD_PLAN.md`: execution status.
- Keep `.env`, API keys, uploaded real documents, local databases and logs containing sensitive data out of Git. Provide `.env.example` with placeholders only. Review `.gitignore` and commit history if a secret is exposed; rotate affected keys.
- Synthetic input fixtures may be versioned if clearly marked. Keep ground truth in a test-only location inaccessible to runtime code and do not publish confidential source material. Use a private repository for collaboration unless permission for public distribution is confirmed.
- Only TL or a designated integration owner should merge shared schema/API changes. Contributors should use isolated databases and avoid competing migration revisions.

### 4.4 Definition of Ready and Done

**Ready:** requirement and business value are understood; entry dependencies verified; acceptance tests defined; owner/reviewer identified; shared contract changes agreed; fixture and environment available.

**Done:** code integrated into the existing app; actual results visible through the intended UI/API; relevant tests and build pass; negative/edge cases covered; evidence and audit controls preserved; no new P0/P1 defects; report includes actual results, remaining limits and instructions for reproduction. For AI tasks, distinguish genuine live API tests from mocks; unavailable credentials or rate limits are a blocker to claiming live success, not permission to fake output.

### 4.5 Codex instructions for all contributors

Each implementation prompt should name the phase and work-package IDs, tell Codex to read existing files first, preserve the working stack and port 5174, implement incrementally, run actual tests, and report changed files, observed results and known limits. Never ask it to fabricate tests, secretly add canned responses, delete user data, expose credentials, or proceed beyond the agreed phase. If a shared contract must change, document the change and coordinate before merging.

---

## 5. Detailed phased execution plan

### Phase 1 — Development environment and version control

**Objective:** reproducible local environment and safe configuration. **Lead:** TL / REL. **Entry:** repository access and development machine.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P01-01 | Verify Python, Node/npm, Git, VS Code and Codex installation; document supported versions | Commands return supported versions; teammate can follow README |
| P01-02 | Configure private repository, branch conventions, ignore rules and dependency manifests | Clean checkout contains no secret or local DB; dependency install succeeds |
| P01-03 | Set `.env.example`, API runtime model settings, local service URLs and port `5174` | Frontend receives no secret; configuration is explicit; API smoke check is separately recorded |
| P01-04 | Add run/start and test instructions; agree on local isolation | Contributors can launch their own frontend/backend/data without collisions |

**Exit gate:** fresh clone setup works; key is server-side; base environment and Git checkpoint recorded. **Evidence:** README, example config, installation verification. Do not claim live AI success from Codex login alone; runtime API credentials and billing are separate.

### Phase 2 — Product requirements and architectural design

**Objective:** establish a common source of truth before implementation. **Lead:** PO + TL. **Entry:** assignment scope agreed.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P02-01 | PRD, personas, JTBD, scope, north star, requirements and exclusions | Every assignment requirement maps to a feature or explicit acceptance gate |
| P02-02 | User journeys, information architecture, wireframes and failure states | Buyer can follow draft → award; supplier is not forced into a template |
| P02-03 | Architecture, canonical entities, API contracts and version strategy | Shared data and ownership boundaries reviewed by TL |
| P02-04 | Commercial rules, AI workflows, evaluation plan and edge-case catalogue | Missing prices, unit/FX ambiguity, quality rules and discount scope are specified |
| P02-05 | Phased build plan, decisions register, issue structure | PO approves MVP boundaries; decisions and open items have owners |

**Exit gate:** reviewed documentation supports development without contradictory rules. **Evidence:** PRD, architecture, data model, business rules, AI workflows, test plan and decision register. Do not reopen all completed design decisions unless a real dependency requires it.

### Phase 3 — Application foundation

**Objective:** establish a functioning web application and persistence layer. **Lead:** TL + BE + FE. **Entry:** Phase 1–2 contracts.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P03-01 | Backend bootstrap, config, database session, health API, error handling | Health returns real status; failures produce useful safe errors |
| P03-02 | React shell, navigation, event list, RFx entry point, API client | App loads on `localhost:5174`; routes call actual backend |
| P03-03 | Database initialization/migration approach, event model and typed DTOs | State survives refresh and restart; invalid inputs rejected |
| P03-04 | Test harness, frontend build/type checks and baseline CI if available | Unit tests and build run from documented commands |

**Exit gate:** UI/API/data integration works; no dependence on static screens pretending to persist data. **Evidence:** startup steps, health response, tests and baseline commit.

### Phase 4 — Procurement data model and realistic synthetic dataset

**Objective:** create a credible, reproducible demo with messy supplier source documents and isolated evaluation truth. **Lead:** PO + BE + QA. **Entry:** Phase 3 database foundation.

**Proposed demo baseline (reconcile with actual fixtures):** NexCart Commerce; annual corrugated packaging RFx; 30 unique SKUs (10 three-ply, 10 five-ply, 6 seven-ply, 4 inserts/sheets); approximately INR 4 crore historical annual spend; INR and piece as comparison basis; 15 buyer questions; delivery locations Gurgaon, Bengaluru, Mumbai. Annual demand × historical unit rates must reconcile to the actual baseline.

| Supplier (fictional) | Raw format / edge | Required supporting content |
|---|---|---|
| Packwell Industries | Excel, 30 rows, non-standard headers, rates per 100 pieces | Questionnaire, synthetic certificate |
| EcoCorr Packaging | PDF, 27 rows, conditional footnote discount | Questionnaire, quality report |
| GlobalPack Solutions | Word, USD, terms in prose | Questionnaire, expired synthetic certificate |
| Shree Packaging | Angled photograph, potentially ambiguous digits/amendment | Questionnaire, technical datasheet |
| PrimeBox Industries | Email, INR/kg by ply, freight extra, historical reference | Historical quotation, questionnaire/evidence as applicable |

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P04-01 | Model RFx lines, quantity, dimensions, ply, GSM, strength, weight, delivery scope and baseline | 30 stable IDs, consistent units, realistic values, baseline reconciles |
| P04-02 | Model supplier identities and questionnaire with mandatory vs informational criteria | Five vendors, 15 questions, explicit pass criteria and evidence requirements |
| P04-03 | Generate actual XLSX, PDF, DOCX, image, EML and supporting fixtures; label synthetic certificates | Files open independently; required edge cases present; no real supplier data |
| P04-04 | Build historical fixtures and documented revision context | Historical data not mistaken for current offer; applicability testable |
| P04-05 | Create independent ground truth for raw observations, evidence, normalization and award tests | Expected data isolated from runtime; holdout/mutation fixtures available |
| P04-06 | Seed buyer/vendor master and authorized history; safe reset | Fresh demo has no pre-extracted current quotes or award answers; reset preserves source fixtures |

**Exit gate:** dataset manifest, counts, hashes and baseline reconcile; synthetic vendor quotes cannot be loaded as current normalized truth. **Evidence:** fixture manifest, generator/reset instructions, evaluation truth and data integrity report.

### Phase 5 — Conversational RFx Co-pilot (AI loop 1)

**Objective:** convert buyer intent into an editable, versioned procurement draft through genuine AI. **Lead:** AI + BE + FE, PO review. **Entry:** Phase 4 schema and question definitions.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P05-01 | Runtime API smoke test and controlled typed RFx functions | Genuine model response; failure is explicit; no canned reply |
| P05-02 | Multi-turn conversation, persisted RFx draft, state retrieval and changes | Buyer changes contract duration and actual database/UI state updates |
| P05-03 | Scope, line import/edit, questionnaire drafting and commercial terms | All 30 items imported; questions and terms editable; assumptions flagged |
| P05-04 | Split conversation/live draft UX, validation, confirmation before publication | Critical omissions block publish; no fabricated quantities/specs |
| P05-05 | Conversation and draft persistence, API tests and published snapshot handoff | Refresh preserves state; Phase 6 can use confirmed version |

**Exit gate:** real multi-turn conversation creates or modifies an RFx; buyer controls publication. **Evidence:** live transcript/tool execution, tests, `PHASE_5_EXIT_REPORT.md`. If publication snapshot was deferred, complete it in Phase 6 before inviting vendors.

### Phase 6 — RFx distribution and response inbox

**Objective:** connect a published RFx to raw supplier responses without mandating a format. **Lead:** BE + FE. **Entry:** approved RFx draft and fixture compatibility check.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P06-01 | Publish immutable RFx revision; supplier selection; generate invitation package from actual scope/items/questions/terms | Five invitations linked to the correct version; changes require a revision |
| P06-02 | Simulated outbox and provider abstraction, dispatch history | UI clearly says simulated; no actual external send without consent |
| P06-03 | Inbox and simulation controls for one/all suppliers; manual upload; email-only response | All five source formats enter inbox; original email retained; no forced template |
| P06-04 | Immutable attachments, MIME/size validation, hash, safe paths, metadata and access | Original byte identity retained; unsupported/encrypted documents surfaced safely |
| P06-05 | Duplicate messages/files, revision history, late/unknown/unmatched responses | Retry does not duplicate; revised and older RFx responses distinguishable |
| P06-06 | Response details, participation and processing status, raw extraction handoff | Counts reflect DB; no false extracted/qualified state; Phase 7 contract available |

**Exit gate:** one published RFx, five simulated invitations, all five incoming raw responses accessible to extraction. Simulator never inserts extraction results. **Evidence:** `PHASE_6_IMPLEMENTATION_REPORT.md`, integration tests and actual inbox walkthrough.

### Phase 7 — AI document intelligence (AI loop 2)

**Objective:** understand supplier responses across formats; preserve original meaning, uncertainty and evidence. Do not calculate final commercial costs or qualify suppliers in this phase. Shared schema and extraction service established in 7A are mandatory integration points.

#### 7A — Common extraction foundation

**Lead:** TL + AI + BE. **Entry:** Phase 6 response and file contracts.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P07A-01 | Common parser interface and format/purpose classification; multi-purpose documents | All adapters emit consistent source blocks; unknown purpose does not discard content |
| P07A-02 | Typed extraction schema for quote headers, items, terms, rules, questionnaire, documentary facts and issues | Null, not applicable, unreadable and conflicting distinguished; raw amount/unit retained |
| P07A-03 | Field evidence model and validation (document/cell/page/block/region/message) | Invalid references flagged; no fabricated coordinates; precise limits disclosed |
| P07A-04 | Real provider, structured output, model/prompt/schema versions, bounded retry/timeout/refusal handling | API failure produces visible failure, not fixture fallback; live smoke test succeeds |
| P07A-05 | Persisted jobs, idempotency, transaction-safe persistence, retry and history | Interrupted job recoverable; no duplicate active observations; old runs retained |
| P07A-06 | Inbox-linked progress/results/source preview, exceptions and activity metadata | Buyer can inspect real extraction and source; processing state separate from validity |
| P07A-07 | Smoke extraction and mutation test, security tests, Phase 7 contract doc | Changing input changes output; no ground-truth runtime access |

**Exit gate:** real document/excerpt → actual API → validated persisted output → evidence → visible result. **Evidence:** `PHASE_7A_IMPLEMENTATION_REPORT.md`, `EXTRACTION_SCHEMA.md`, live test record. If already implemented, audit rather than duplicate.

#### 7B — Excel quotation intelligence

**Lead:** AI + BE. **Entry:** 7A. **Status:** reported complete; protect regression baseline.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P07B-01 | Parse sheets, cell coordinates, merged headers, hidden content, number formats, formula/cached values | Cells referenced accurately; no macro/external link execution; unavailable formula results flagged |
| P07B-02 | AI semantic extraction of product rows, renamed/reordered headers, units and commercial notes | Real Packwell source processed; subtotal/header rows not treated as products |
| P07B-03 | Field-level sheet/cell evidence and workbook preview | Critical value can be traced to source; missing currency/terms not guessed |
| P07B-04 | Original, mutated and unseen workbook tests; independent metrics | Source change updates extraction; no fixture-specific hardcoding; tests report live vs mock |

**Exit gate:** real 30-row Excel fixture extracted with per-100 basis preserved and evidence available; unresolved data explicit. **Evidence:** `PHASE_7B_IMPLEMENTATION_REPORT.md`, Excel evaluation and regression suite.

#### 7C — PDF quotation intelligence

**Lead:** AI + BE; FE source viewer; QA. **Entry:** 7A/7B baseline verified. **Immediate next phase.**

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P07C-01 | Page text/layout parser; preserve order, blocks, tables, notes and page IDs | Repeated headers and subtotals not converted to items; every inspected/failed page recorded |
| P07C-02 | Page-level native parsing vs multimodal fallback for scans and mixed PDFs | Scan processed via real vision or explicit failure; encrypted/corrupt PDF not fabricated |
| P07C-03 | AI extraction and cross-page reconciliation of prices, technical facts, footnotes, freight and terms | EcoCorr's actual 27 quoted lines captured; conditional discount retains threshold, scope and wording |
| P07C-04 | Evidence to actual page/block/excerpt; relevant-page preview; partial/error state | Clicking price/discount opens original source; no invented page locations |
| P07C-05 | Live original, scan, modified, unseen, conflicting and injection test inputs | Actual metrics recorded; existing Excel workflow remains functional |

**Exit gate:** PDF table and footnote facts are genuinely extracted, not applied prematurely; raw coverage count is visible. Exact missing RFx SKUs are established only after confirmed mapping in Phase 8. **Evidence:** `PHASE_7C_IMPLEMENTATION_REPORT.md`, PDF evaluation, source evidence examples.

#### 7D — Word quotation intelligence

**Lead:** AI + BE; FE/QA support. **Entry:** shared 7A–7B contract; can develop in parallel with 7C in isolated branch.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P07D-01 | Parse DOCX paragraphs and tables in document order, headings, relevant headers/footers; identify unsupported embedded content | Mixed prose/table order preserved; tracked changes/text boxes/footnotes handled or limitation shown |
| P07D-02 | AI extract prices and conditions from prose; preserve product/group/quote scope | USD values retained; MOQ per dispatch not annual; payment trigger and named delivery terms preserved |
| P07D-03 | Reconcile duplicate and conflicting prose/table observations | No silent overwrite or product-scope leakage |
| P07D-04 | Paragraph/table source reference and preview | Source traceable; no invented DOCX page numbers |
| P07D-05 | Original, mixed-currency, revised, unseen and adversarial tests | GlobalPack actual fixture processed; model output changes with price; regression passes |

**Exit gate:** real Word quotation including USD and embedded terms extracted with traceable scopes; no FX conversion in raw extraction. **Evidence:** `PHASE_7D_IMPLEMENTATION_REPORT.md`, Word evaluation and parser limitations.

#### 7E — Image and rate-card intelligence

**Lead:** AI; FE source review; QA. **Entry:** shared 7A–7B contract and vision-capable runtime model.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P07E-01 | Preserve original bytes/hash and orientation; validate decoded size and type | Original always accessible; invalid/oversized images fail safely |
| P07E-02 | Conservative orientation, deskew, perspective correction and contrast adjustment; preserve processed derivative | No generative reconstruction of missing text; fallback to original if correction unsafe |
| P07E-03 | Real multimodal extraction; bounded second look at disputed/high-impact fields where useful | Angled rate card genuinely processed; candidate readings and uncertainty retained |
| P07E-04 | Original/processed zoom and pan, source region when verified, exception for unreadable or ambiguous field | Buyer can inspect source; unresolved price blocked from award-ready data; no fake confidence percentage |
| P07E-05 | Test clean, rotated, cropped, low-light, ambiguous, handwritten, unseen actual photograph and adversarial image | Incorrect unflagged critical values counted; abstentions reported; no false completeness |

**Exit gate:** Shree source is processed without replacing it with a cleaner fixture; ambiguities are visible; actual vision tests run. Physically photograph a printed synthetic rate card for the demo if feasible. **Evidence:** `PHASE_7E_IMPLEMENTATION_REPORT.md`, original/processed examples, image evaluation.

#### 7F — Email and historical context intelligence

**Lead:** AI + BE; PO/QA for applicability rules. **Entry:** Phase 6, 7A–7B, historical fixture contract; coordinate reconciliation with 7C–7E.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P07F-01 | Parse EML/stored email bodies, MIME, message/revision context, attachments, quoted threads; sanitize HTML | Current offer distinguishable from quoted historical thread where supported; no remote tracking/script execution |
| P07F-02 | Real AI interpretation of terse pricing, product-group rules and exclusions | INR 42/kg for 5-ply and INR 38/kg for 3-ply represented as rules, not fabricated 30 SKU quotes |
| P07F-03 | Detect historical references and retrieve bounded candidates for same supplier/category/item/specification/period | Source and revision preserved; multiple/missing matches unresolved |
| P07F-04 | Validate carry-forward applicability; capture email amendments and conflicts | Ambiguous “rest same as last year” not authorized automatically; current + historical evidence linked |
| P07F-05 | Email UI, pricing-rule display, history candidate inspection and exceptions | Freight extra with unknown amount shown; no zero assumption; unsupported terms remain unresolved |
| P07F-06 | Live terse/unseen/mutated email and historical mismatch, stale thread, conflict and injection tests | Changing source or history changes actual output; no unsupported carry-forward |

**Exit gate:** actual email-only quote and history candidates extracted; per-kg conversion deferred until verified weight in Phase 8. **Evidence:** `PHASE_7F_IMPLEMENTATION_REPORT.md`, historical reference evaluation and email trace.

#### 7G — Questionnaire, supporting documents and reconciliation

**Lead:** AI + BE + PO + QA. **Entry:** integrated 7B–7F outputs and published question/policy schema.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P07G-01 | Real AI question-answer extraction and mapping by explicit ID or semantic match across formats | All actual answers mapped or flagged; unanswered/conditional/no/not applicable distinct |
| P07G-02 | Extract certificate entity, issuer, dates, scope; technical datasheets, test results and capacity period/units | Source facts preserved; certificate not represented as independently authenticated |
| P07G-03 | Claim/evidence linkage and deterministic consistency findings | Expired, missing, wrong-entity, scope and spec mismatches surfaced; capacity declared vs verified distinct |
| P07G-04 | Reconcile quote, email, historical references, questionnaire, technical and quality documents | Explicit revisions linked; conflicts preserved; no last-write-wins; original observations retained |
| P07G-05 | Integrated supplier response UI with answers, evidence and actionable exceptions | Commercial and quality facts inspectable together; no hardcoded supplier pass/fail |
| P07G-06 | Full five-supplier integration run plus unseen questionnaire/cert and contradiction tests | Actual extraction and evidence from every format; final qualification inputs ready for Phase 8 |

**Exit gate:** all five supplier responses yield structured observations or explicit limitations; mandatory evidence gaps and contradictions visible. **Evidence:** `PHASE_7G_IMPLEMENTATION_REPORT.md`, questionnaire and reconciliation evaluation.

#### Phase 7 exit audit — cross-format readiness

**Lead:** QA + TL + PO (independent review). **Entry:** 7A–7G merged.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P07X-01 | Clean isolated run from raw fixtures; live API execution across all formats | No precomputed output; live vs mocked records explicit; rerun is reproducible |
| P07X-02 | Evaluate line/field accuracy, evidence, historical references, ambiguity, contradictions and review burden | Denominators, failures, latencies, token usage/cost where available; no estimated scores presented as measured |
| P07X-03 | Audit security, idempotency, raw data, source integrity and regression | No unsupported critical acceptance or fabricated missing values on evaluated cases |
| P07X-04 | Review Phase 8 handoff schema and address blockers | Mapping, normalization and qualification can consume actual observations without guessing |

**Exit gate:** PO/TL/QA record Go/No-Go, known limits and critical defects. **Evidence:** `PHASE_7_EXIT_REPORT.md` and consolidated evaluation. Do not proceed to final commercial decision features with unaddressed critical extraction defects.

### Phase 8 — SKU mapping, commercial normalization, exception resolution and eligibility

**Objective:** convert raw extracted facts into trustworthy, comparable supplier offers. **Lead:** BE + PO, with AI/FE/QA support. **Entry:** Phase 7 exit audit; raw observations and evidence contracts stable. This is the financial correctness foundation for all subsequent phases.

#### 8A — Item mapping and group-rule applicability

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P08A-01 | Deterministic exact SKU/alias matching; compare technical dimensions after unit conversion, ply, GSM, grade and relevant tolerances | Correct match only when required attributes agree; incompatible candidate flagged |
| P08A-02 | Real AI semantic candidate selection for unmatched descriptions; validate proposed RFx IDs and specification conflicts | Different vendor descriptions and row order handled; ambiguous/multiple matches require review |
| P08A-03 | Apply group-level pricing rules only to matching RFx items; verify coverage and specificity precedence | INR/kg rules attach only to applicable ply/spec scope; conflicting explicit rates are not silently replaced |
| P08A-04 | Buyer mapping correction, duplicate and extra item handling; derived coverage per supplier | 27 mapped distinct lines yields three not-quoted lines only when source processing complete; partial extraction remains unknown |

**Boundary:** a confirmed mapping is not necessarily a compliant technical offer. Retain technical deviations and evaluate relevant policy separately.

#### 8B — Commercial normalization

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P08B-01 | Decimal-based price-basis conversion; currency metadata and buyer-approved FX rates with date/source | INR 4,200/100 pieces = INR 42/piece; USD 0.48 × demo rate 87 = INR 41.76/piece |
| P08B-02 | Convert per-kg pricing only with verified applicable mass; preserve unit conversion evidence | INR 42/kg × 0.65 kg/piece = INR 27.30/piece; unknown weight blocks conversion |
| P08B-03 | Compute unconditional discount, explicit freight and other cost components; document cost basis and tax policy | INR 42 less 5% plus INR 1.50 freight = INR 41.40/piece; unknown freight blocks delivered-cost status |
| P08B-04 | Capture conditional/volume discounts, MOQ, delivery location, lead time, capacity and quote validity | Thresholds retain scope, operator, units and period; award-dependent discounts not baked into base comparison |
| P08B-05 | Persist versioned normalized offers, original evidence links and calculation breakdown; recalculate on changes | FX/weight/corrections update derived values; old records/history retained; impacted scenarios marked stale |

**Illustrative cost basis (must be approved by PO):** INR per piece, delivered to defined RFx scope, excluding recoverable GST if policy permits, including stated non-recoverable taxes, duties and freight. Do not conflate ex-works prices with delivered costs. An incomplete delivered cost may be displayed as a partial base price with a warning, but is not award-ready on the delivered basis. Avoid double-counting freight or discounts. Use documented unit/FX precision and rounding at a consistent stage. Baseline savings must compare equivalent demand, period, geography and cost basis.

#### 8C — Validation centre and human review

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P08C-01 | Generate actionable exceptions from mapping, evidence, historical applicability, ambiguity, costs and eligibility | Issue has stable ID, affected supplier/line/field, severity, evidence and required action |
| P08C-02 | Buyer review UI with source preview, confirm/correct/remap, request clarification or exclude | Original observation never overwritten; reason and actor recorded; unresolved critical values blocked |
| P08C-03 | Conflict resolution and revision precedence; approve supported historical carry-forward | Current supplier reference and historical source linked; unsupported carry-forward remains blocked |
| P08C-04 | Recompute derived offers, coverage and downstream state; prioritize material exceptions | Resolved issue updates matrix and scenario invalidation; retry does not duplicate exception |

**Review rule:** a missing alternative supplier price does not have to block the entire event if every awarded line has an eligible, complete, comparable offer and exclusions are explicit. Do not force the buyer to resolve irrelevant alternatives. Unresolved critical issues affecting selected offers or mandatory policy block approval.

#### 8D — Deterministic supplier qualification

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P08D-01 | Versioned mandatory and informational criteria from published questionnaire; evaluate against explicit date and evidence policy | No criteria invented by LLM; every result cites policy and source |
| P08D-02 | Evaluate answer, certification validity/entity/scope, technical conformity and evidence requirements | Missing required evidence → Pending; confirmed policy violation → Fail; valid dates alone do not authenticate certificate |
| P08D-03 | Aggregate criterion-level results into supplier eligibility, with line/site-specific restrictions where policy requires | All mandatory criteria satisfied → Qualified; any fail → Disqualified; otherwise Pending |
| P08D-04 | Qualification review and audit, updated documents, capacity normalization and eligibility snapshot | Re-evaluation uses actual revised evidence; changed status invalidates affected award scenarios |

**Exit gate:** actual five-supplier data produces a versioned 30×5 coverage/comparability grid, original and normalized rates, clear missing/blocked states, criterion findings and eligible supplier set. All defined arithmetic tests pass exactly. **Evidence:** `PHASE_8_IMPLEMENTATION_REPORT.md`, rule tests, mapping evaluation, source-linked manual review and qualification outcomes. No hardcoded vendor eligibility or prices.

### Phase 9 — Techno-commercial comparison workspace

**Objective:** replace the manual comparative statement with one coherent, source-linked workspace. **Lead:** FE + BE + PO. **Entry:** Phase 8 read model and status definitions; UI development can begin on typed non-production test fixtures earlier.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P09-01 | Versioned comparison API/read model with 30 RFx lines and five suppliers (150 potential cells) | All combinations visible; absent quote not zero; revision and normalization basis shown |
| P09-02 | Dense matrix with sticky SKU/quantity columns, supplier headers, sort/filter/search, original vs normalized/extended cost | Lowest eligible comparable rate highlighted; lower ineligible or incomplete rates clearly distinguished |
| P09-03 | Questionnaire, technical, commercial terms and supporting document views | Buyer sees qualification reasons and source documents alongside price data |
| P09-04 | Evidence drawer with raw value, conversion breakdown, source excerpt/page/cell/paragraph, audit and exception link | Click any material cell to inspect origin; missing evidence explicitly shown |
| P09-05 | Coverage, event spend, qualification and review summaries from real backend | Counts reconcile; partial quote totals labelled with coverage; not compared as full totals |
| P09-06 | Empty/loading/error/partial-response states; accessibility and full-data browser test | Buyer can complete review at 30×5 scale without relying on colour alone |

**Exit gate:** source-linked commercial and technical comparison renders from extracted and normalized records, updates after corrections and contains no fabricated dashboard metrics. **Evidence:** `PHASE_9_IMPLEMENTATION_REPORT.md`, screenshots, API/UI reconciliation tests. Ranking incomplete baskets as cheapest overall is a critical defect.

### Phase 10 — Conversational procurement analyst (AI loop 3)

**Objective:** let buyers interrogate the whole RFx in natural language using real tools and actual data. **Lead:** AI + BE + FE. **Entry:** Phase 8–9 data contracts; Phase 11 solver integration required for award questions.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P10-01 | Typed read-only tools for RFx summary, supplier/line quotes, coverage, quality, commercials, evidence and filtered/grouped aggregation | Validated event scope and inputs; no arbitrary SQL/Python execution |
| P10-02 | Supplier total comparison, price variation, savings and FX sensitivity calculation services | Full vs partial basket and eligibility rules respected; deterministic calculations |
| P10-03 | Real function-calling orchestration with bounded loops, conversation state, tool result and error handling | Unseen question selects appropriate actual tool; unsupported request explained; no canned Q&A |
| P10-04 | Render text, tables, charts and metrics from structured results; source and assumption links | Numbers in prose/chart/table reconcile to tool output; export request produces genuine data |
| P10-05 | Follow-up context and filter/scenario changes; integration with Phase 11 optimization and Phase 12 export | “Only qualified vendors” and revised 60% cap alter actual query/scenario; no hidden policy relaxation |
| P10-06 | Activity log, data version, tool arguments/results and security boundaries; read-only by default | No hidden model reasoning exposed; no commercial writes or approval via analyst text alone |
| P10-07 | Independent question suite (at least 20 suggested, include paraphrases, compound queries, missing information, changed data) | Actual answers evaluated; unsupported queries labelled; revised quote changes outcome |

**Core tool catalogue (names illustrative):** `get_rfx_summary`, `get_supplier_details`, `get_line_item_quotes`, `compare_supplier_totals`, `get_missing_line_items`, `get_quality_eligibility`, `get_price_variance`, `get_commercial_terms`, `get_source_evidence`, `query_comparison`, `calculate_fx_sensitivity`, `calculate_sourcing_scenario`, `generate_export`. The model chooses validated tools; backend returns authoritative data; model summarizes it. Do not give the LLM unrestricted database or code execution access.

**Exit gate:** evaluator can ask a novel question, see real tool execution and reproducible answer in appropriate format, then change an input and see a correct changed answer. **Evidence:** `PHASE_10_IMPLEMENTATION_REPORT.md`, question-suite results, real tool-call traces and browser demonstration. Mark scenario/export capabilities incomplete until integrated with their actual services.

### Phase 11 — Sourcing optimization and award scenarios

**Objective:** find defensible sourcing allocations using deterministic business constraints. **Lead:** BE/optimization engineer + PO + QA. **Entry:** stable Phase 8 normalized offers and qualification policy. Can be developed alongside 9–10 against agreed contracts.

#### Mathematical model (MVP)

For RFx item `i`, supplier `j`, quantity `Q_i`, comparable unit cost `C_ij`, and binary award variable `x_ij`:

```
Minimize: sum_i sum_j (Q_i * C_ij * x_ij)
Subject to:
  sum_j x_ij = 1 for every required item i
  x_ij = 0 if offer is missing, blocked, technically ineligible or supplier not qualified
  supplier allocated demand <= applicable committed capacity (matching unit/period/scope)
  supplier allocated spend <= concentration limit * total awarded spend (if specified)
  total awarded spend <= budget (if specified)
  applicable MOQ, lead-time, delivery-location and commercial constraints
```

The model above assumes fixed comparable unit costs. If a discount is contingent on actual awards, extend the objective and constraints correctly or explicitly exclude it from the scenario, with a visible warning. A discount threshold must be evaluated over qualifying supplier-awarded volume or spend, not the entire RFx demand. Use consistent integer scaling and safe precision for a solver requiring integers. MOQ per dispatch cannot be checked using annual volume alone unless dispatch quantities are available. Unsupported constraints must be disclosed and must not be silently marked satisfied.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P11-01 | Define typed scenario request, snapshot, eligible candidate matrix and cost objective | Excluded offers and reasons explicit; all 30 required lines considered |
| P11-02 | Cheapest complete single supplier and lowest-cost eligible split | Single excludes incomplete baskets; split independently reconciles each assigned line and quantity |
| P11-03 | Solver constraints: spend concentration, applicable capacity, budget, delivery/lead time and supplier restrictions | Constraints validated with independent small test cases; no automatic relaxation |
| P11-04 | Conditional-discount treatment, currency sensitivity and rounding policy | Conditions correctly enforced or excluded with clear limitation; FX override scenario isolated from approved base |
| P11-05 | Solution statuses and diagnostics, allocation breakdown, comparable baseline savings and trade-offs | Optimal vs feasible vs infeasible vs unknown distinguished; no fake optimum or partial award claimed as complete |
| P11-06 | Scenario comparison UI and analyst tool integration | Buyer changes constraint and actual allocation recomputes; source/exclusion drill-down available |
| P11-07 | Snapshot versioning and staleness; final approval eligibility handoff | Changed underlying quote, RFx, FX or policy marks affected scenario stale |
| P11-08 | Solver verification on hand-calculated toy cases and full five-vendor event | Allocation, totals, all enforced constraints and solver status independently checked |

**Exit gate:** actual normalized data produces single and split scenarios; quality-failed supplier receives no award under mandatory policy; concentration cap changes outcome or reports infeasible; allocations and totals reproducible. **Evidence:** `PHASE_11_IMPLEMENTATION_REPORT.md`, solver checks, calculation traces, scenario comparison. No PO is created automatically.

### Phase 12 — Exports, auditability and award approval

**Objective:** deliver a reviewable decision package and prevent invalid recommendations from being finalized. **Lead:** BE + FE + PO + QA. **Entry:** integrated comparison, analyst and solver.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P12-01 | Export actual comparison and scenario to XLSX: executive summary, RFx items, commercials, questionnaire, allocation, exceptions, evidence, assumptions | Workbook opens; totals and row coverage match scenario/API exactly; no formula injection from vendor strings |
| P12-02 | Analyst-triggered table/chart data export and links to selected scenario | Files generated from real tool results, not demo placeholders; scope/version indicated |
| P12-03 | Audit trail for extraction, correction, reconciliation, eligibility, revisions, scenarios and approvals | Actor, timestamp, old/new value, reason and references retained; no secrets or hidden reasoning logged |
| P12-04 | Final approval guard: full coverage, selected offers comparable, valid mandatory qualification, all enforced constraints satisfied, scenario current | Block stale/infeasible/critical-unresolved scenario; require explicit buyer approval; no external award dispatch |
| P12-05 | Source/document access control, upload protections, bounded AI calls, safe downloads and export checks | No path traversal, unrestricted secret access, prompt override or untrusted spreadsheet formulas |
| P12-06 | Inspectable recommendation report, exclusions and assumptions, version fingerprint | Independent reviewer can reconstruct decision from source and calculation basis |

**Exit gate:** workbook reconciles to actual scenario; final recommendation cannot be approved with critical unresolved selected offers or violated mandatory constraints; audit history survives revisions. **Evidence:** `PHASE_12_IMPLEMENTATION_REPORT.md`, exported sample, security tests and approval/staleness tests. Basic evidence/security/audit mechanisms should already exist from earlier phases; this phase consolidates them.

### Phase 13 — End-to-end QA and AI evaluation

**Objective:** prove the product works on realistic inputs and failure states, not just a scripted path. **Lead:** QA, with TL/PO review. **Entry:** Phases 1–12 integrated. Tests run throughout development, with a consolidated release gate here.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P13-01 | Fresh setup and full browser E2E journey from RFx creation through export | Real application state flows across all modules; all five suppliers and 30 items covered |
| P13-02 | Independent extraction, evidence, mapping and question-answer evaluations; unseen/mutated and adversarial inputs | Per-format and aggregate results, denominators, failures, unsupported cases, live vs mock clearly reported |
| P13-03 | Deterministic finance, eligibility and solver tests including rounding, unknowns, discounts, coverage, constraints and staleness | All critical arithmetic and award-invariant checks pass |
| P13-04 | Failure and resilience tests: invalid files, duplicates, interrupted jobs, API rate limits/auth/outage, contradictory revisions | Explicit recoverable states; no fake fallback; data preserved |
| P13-05 | Security review: vendor prompt injection, unsafe uploads, file access, secret scanning, formula injection, public AI endpoint limits | Critical vulnerabilities closed before release; no credentials in repository |
| P13-06 | Defect triage, fix/retest and release candidate | No unresolved critical/high release-blocking defects; actual results recorded |

**Exit gate:** QA issues Go/No-Go with evidence; agreed release tests pass. If a live test cannot run, record blocked status and do not claim a full working release. **Evidence:** `TEST_REPORT.md`, evaluation scorecard, defect register, E2E recording or screenshots and logs.

### Phase 14 — Final enterprise UX and product polish

**Objective:** ensure the working system is understandable, efficient and credible to procurement buyers. **Lead:** FE/UX + PO + QA. **Entry:** integrated working core; UI refinements can begin earlier but must not compromise real functionality.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P14-01 | Review actual rendered event, RFx, inbox, validation, comparison, analyst and award screens | Navigation follows buyer journey; no dead ends or redundant disconnected flows |
| P14-02 | Improve dense table layout, sticky columns, source drawer, status labels and exception prioritization | Buyer can locate price, eligibility and source quickly; states not conveyed by colour alone |
| P14-03 | Consistent design system, spacing, typography, keyboard/focus access, labels and responsive fallback | Usable in demo desktop viewport; loading/error/empty states are informative |
| P14-04 | Analyst output readability, chart labelling, scenario trade-offs, export and approval feedback | Actual values and assumptions visible; no invented UI data or deceptive confidence labels |
| P14-05 | Usability walkthrough and regression test after polish | Existing live AI, calculation, comparison and export behaviour preserved |

**Exit gate:** evaluator can drive the demo without developer assistance for normal actions; buyer can inspect and resolve uncertainty; no visual polish hides data limitations. **Evidence:** `PHASE_14_IMPLEMENTATION_REPORT.md`, screenshots and usability notes.

### Phase 15 — Deployment, demo and assignment submission

**Objective:** deliver a reproducible, stable prototype and the three assignment deliverables. **Lead:** REL + PO + TL + QA. **Entry:** release candidate and final QA/UX gates.

| Work package | Implementation / output | Acceptance check |
|---|---|---|
| P15-01 | Fresh-clone setup with dependency locks, `.env.example`, start/reset instructions, runtime model capability check | New contributor can start the app and run real AI with their authorized key; port 5174 preserved locally |
| P15-02 | Decide local vs hosted deployment; if hosted, persistent DB/files, access gate, safe secret configuration, HTTPS and usage limits | App survives restart; no unrestricted public costly endpoints; external access tested if required |
| P15-03 | Demo dataset reset, preflight and recovery path; retain source fixtures, isolate test DB | Can repeat live flow; API failure is disclosed rather than replaced by fake output |
| P15-04 | Record analyst conversation walkthrough using genuine application outputs | Text/table/chart/export and quality-qualified award scenario visibly executed; no scripted fake answers |
| P15-05 | Write one-page product decision note with rationale, deliberate exclusions and measured evidence/limitations | Addresses ugly edges, trust and judgment; no unverified performance claims |
| P15-06 | Package prototype access, recording, one-page note and optional supporting README/evaluation reports | Links and permissions verified; repository confidentiality respected; evaluator can run or drive demo |
| P15-07 | Final smoke test, version/tag and handoff | Tested commit identified; known limitations and prerequisites documented |

**Exit gate:** working prototype ready for evaluator-driven demo, recorded analyst walkthrough and one-page decision note delivered. Hosted link is optional unless explicitly required; do not delay an otherwise working prototype for unnecessary infrastructure. **Evidence:** `PHASE_15_RELEASE_REPORT.md`, release tag/commit, demo checklist and submission links.

---

## 6. Cross-cutting procurement and AI guardrails

| Risk / edge case | Required system behaviour | Test owner |
|---|---|---|
| Vendor quotes 27 of 30 lines | Show three not quoted only when confirmed by mapping and sufficient extraction coverage; partial totals cannot rank as complete | QA + BE |
| Vendor USD quote | Retain original USD; convert using approved FX rate/date and explicit delivered-cost assumptions | BE + QA |
| Per 100 pieces vs per box | Normalize using exact basis quantity; original rate and calculation trace visible | BE + QA |
| Per kg without verified box mass | Block per-piece conversion; no guessed weight | PO + BE |
| Footnote conditional discount | Capture scope/threshold; apply only if actual award meets condition, or explicitly exclude | PO + BE |
| Freight extra, amount unknown | Partial cost only; block delivered-cost comparability | BE |
| Angled, cropped or blurry photo | Real vision, conservative preprocessing; uncertain/unreadable values flagged; original available | AI + QA |
| “Rest same as last year” | Retrieve bounded historical candidates, confirm scope/applicability; no unsupported carry-forward | AI + PO |
| Duplicate or revised quote | Idempotent processing; immutable originals; explicit valid precedence; unresolved conflict flagged | BE |
| Claimed valid certificate, document expired | Separate claim and documentary fact; policy decides criterion result | PO + QA |
| Missing mandatory answer | Pending unless explicit policy defines another result; never auto-pass | PO |
| Technical mismatch | Flag deviation; apply explicit supplier/line eligibility rules, not price alone | PO |
| Vendor prompt injection | Treat all supplier content as untrusted; extraction cannot alter policy/award or access unrestricted tools | AI + QA |
| AI refusal, timeout, rate limit | Retry within bounds; expose failure/partial state; no mock fallback pretending success | AI + BE |
| Changed FX, quote or requirements | Recompute affected derived data, invalidate stale scenario; preserve audit history | BE |
| No feasible award | Explain supported diagnostic findings; do not silently relax constraints | BE + QA |
| Unsupported analyst request | Explain limitation; request necessary data/clarification instead of hallucinating | AI |
| Public demo abuse | Private or gated access, upload/usage limits, server-side keys; no real confidential documents | REL |

**Trust rule:** Every commercial value is a source claim; every computed value has a deterministic derivation; every award has a versioned input snapshot and explicit approval. Automated evidence checks do not guarantee correctness or independent authenticity.

---

## 7. Evaluation strategy and release gates

### 7.1 Independent test design

- Keep expected observations, mappings, calculations and award answers separate from production/runtime inputs. A synthetic fixture generator may write both raw documents and test truth, but runtime code must not read the truth file or use supplier-specific answer keys.
- Include original demo fixtures, changed prices, reworded/reordered inputs, unseen independently created documents and adversarial cases. Record fixture/version hashes, model/prompt version, date, run ID and test configuration.
- Deterministic unit tests may use a mocked model to verify failure/state handling. Report separately from live AI tests; mocks do not satisfy the assignment's real-extraction/reasoning requirement.
- For genuinely unreadable input, evaluate appropriate abstention separately from extractable-field recall. Record every incorrect value, missed value, unnecessary review and unsupported claim. Avoid cherry-picking successful attempts.
- Re-run earlier format regression tests when changing shared schemas, parsers or extraction prompts; run financial/award tests whenever normalization or solver logic changes.

### 7.2 Proposed quantitative acceptance targets (not measured results)

| Metric | Definition | Demo target / release condition |
|---|---|---|
| Line detection precision | TP detected source lines / all detected source lines | ≥98% |
| Line detection recall | TP detected source lines / actual extractable source lines | ≥98% |
| Critical-field precision | Correct extracted critical fields / attempted critical field outputs | ≥98% |
| Critical-field recall | Correct critical fields / expected extractable critical fields | ≥95% |
| Mapping accuracy | Correct confirmed mappings / confirmed mappings evaluated | ≥98%; also report coverage and unresolved rate |
| Evidence correctness | Correct field-supporting references / evidence references evaluated | ≥98%; report coverage separately |
| Evidence coverage | Critical fields with supporting evidence / critical fields extracted | Measure; all remaining gaps explicitly flagged |
| Questionnaire mapping | Correct question associations / expected extractable associations | ≥95% |
| Historical resolution | Correctly resolved / independently resolvable references | ≥95%; unsupported carry-forward = 0 |
| Critical error escape | Wrong critical fields accepted without flag / critical fields evaluated | 0 on release evaluation set |
| Missing-value fabrication | Unsupported filled values for missing source facts | 0 on release evaluation set |
| Deterministic calculation / award tests | Passing exact arithmetic and enforced constraint tests / tests | 100% |
| Duplicate active records | Duplicate records caused by repeated processing | 0 |
| Analyst correctness | Correct grounded responses / answerable evaluation questions | Measure; proposed ≥95% on the agreed suite; zero unsupported critical financial claims |
| Review burden | Unique actionable issues, review time and straight-through rate | Establish baseline; report actual counts |
| Processing cost/latency | Measured duration and token/usage cost per format and response | Establish baseline, including failures/retries |

Record exact counts and denominators; targets on a small synthetic demo do not imply production-wide reliability. If non-blocking accuracy targets are missed, document affected cases, review safeguards and product trade-offs. A critical incorrect accepted price or an invalid approved award is a release blocker irrespective of aggregate accuracy.

### 7.3 Minimum end-to-end acceptance matrix

| Test ID | User action / challenge | Expected outcome |
|---|---|---|
| E2E-01 | Draft RFx in natural language, import 30 lines, change a term | Real AI updates persisted structured draft |
| E2E-02 | Publish and invite five suppliers | Versioned RFx and simulated dispatch records |
| E2E-03 | Simulate all five raw responses | Actual raw emails/attachments stored; no pre-extracted quotes |
| E2E-04 | Process Excel, PDF, Word, image and email | Real provider calls; actual observations and evidence or explicit failure |
| E2E-05 | Inspect PDF footnote, USD and per-100 rates | Conditions and original units retained; comparable costs recompute correctly |
| E2E-06 | Inspect incomplete PDF and cropped/ambiguous photo | Missing vs unknown distinguished; review required; no invented prices |
| E2E-07 | Review email group rates and historical reference | Verified weight required; freight unknown; unsupported history blocked |
| E2E-08 | Inspect questionnaire and expired certificate | Criterion-level evidence; failed supplier excluded by policy |
| E2E-09 | Correct source-backed exception | Audited change; dependent matrix updates |
| E2E-10 | Open commercial comparison and sources | 150 potential cells and questionnaire/documents; eligibility visible |
| E2E-11 | Ask previously unseen compound question | Real tool calls and grounded text/table/chart answer |
| E2E-12 | Modify vendor source price and rerun | Fresh extracted result, normalized cost and analytics reflect change |
| E2E-13 | Ask cheapest qualified split and then 60% cap | Real solver allocation or explicit infeasibility; constraints visible |
| E2E-14 | Recalculate with alternate FX | Scenario isolated; assumptions and relevant charges explicit |
| E2E-15 | Attempt approval after quote revision | Stale scenario blocked until recalculated/reviewed |
| E2E-16 | Approve valid recommendation and export | Excel totals reconcile; source references and assumptions included |
| E2E-17 | Upload malicious instruction/duplicate/invalid source | Safe behaviour, no policy override or duplicate active quote |
| E2E-18 | API outage, restart and reset | Transparent recovery and repeatable demo; no fabricated results |

### 7.4 Defect triage

| Severity | Examples | Release policy |
|---|---|---|
| Critical | Wrong accepted price, missing converted to zero, invalid award, exposed key, hardcoded AI output, lost source data | Stop release; fix and retest |
| High | Cannot process required format, live analyst unusable, missing evidence for critical selected quote, stale scenario approved | Fix before release or explicit scope limitation where assignment still satisfied; core gaps are blockers |
| Medium | Non-critical format limitation, extra review effort, usability issue with workaround | Record and prioritize |
| Low | Cosmetic inconsistency, minor copy issue | Fix if time permits |

---

## 8. Parallel execution and work allocation

### 8.1 Immediate team kickoff

Before new development, run a baseline audit on the actual repository: verify Phase 6/7A/7B reports, current branch, database schema, raw fixture paths, runtime provider, tests and frontend port. Freeze the 7A extraction contract for parallel adapter work. If prerequisite evidence is missing, address the blocker rather than rebuilding completed features.

### 8.2 Suggested collaboration streams

| Stream | Primary owner role | Work available now / next | Dependency and merge boundary |
|---|---|---|---|
| A — PDF + Word | AI/BE | P07C and P07D packages | Shared schema; adapters isolated; one integration reviewer |
| B — Image intelligence | AI/FE | P07E packages, physical photo test and source viewer | Vision provider and common evidence model |
| C — Email + historical | BE/AI | P07F packages | Phase 6 and historical schema; coordinate rule/observation changes |
| D — Procurement rules | PO/BE | Specify Phase 8 mapping, conversion, qualification, discount/solver contract and tests now | Implement integration against approved Phase 7 exit contract |
| E — QA and evidence | QA | Independent fixtures, live evaluation harness, 7B baseline and per-format tests | Must not share runtime answer keys; test ownership independent where possible |
| F — Buyer UX | FE | Shared source-viewer improvements; comparison/validation design and typed UI components | Integrate actual APIs after 7/8 contracts stabilize; no mock production values |
| G — Decision intelligence | BE/AI | Design Phase 10 tool schemas and Phase 11 solver toy tests | Integrate after Phase 8; solver and analyst can progress concurrently |
| H — Integration/release | TL/REL | PR reviews, migrations, secrets, run instructions, CI and eventual release | Shared contract changes reviewed centrally |

If there is only one coding agent/contributor, execute 7C → 7D → 7E → 7F → 7G → 7 Exit → 8 → 9 → 10/11 → 12 → 13 → 14 → 15. For several collaborators, 7C–7F may be developed in parallel, but must merge and pass regression before 7G final reconciliation. Avoid simultaneous edits to the same schema, migration, shared UI component or AI provider without coordination.

### 8.3 Milestone-based scheduling (not calendar commitments)

| Milestone | Completion boundary | Exit deliverable |
|---|---|---|
| M0 — Baseline | Verify 1–7B | Working checkpoint and readiness report |
| M1 — Raw intelligence | 7C–7G + exit | Five-format extraction, questionnaire/evidence, measured evaluation |
| M2 — Commercial truth | 8 | Normalized comparison-ready data and qualification rules |
| M3 — Decision workspace | 9–11 | Matrix, real conversational analysis, real award scenarios |
| M4 — Defensible output | 12–13 | Export, approvals, audit, integrated QA |
| M5 — Submission | 14–15 | Polished prototype, recorded walkthrough, one-page note |

Assign actual dates after reviewing codebase, contributor availability, API budget and assignment deadline. No completion date or engineering estimate is asserted in this plan. Track critical path, blockers and actual throughput in GitHub Projects if the team uses it.

### 8.4 Daily coordination

Use a short asynchronous update in the issue or team channel: completed work and PR, tests actually run, next package, blockers, shared-contract changes and decisions required. TL resolves integration conflicts; PO resolves procurement policy ambiguity. Prefer working vertical slices to broad UI-only completion. Commit after verified checkpoints and avoid feature expansion while critical defects remain open.

---

## 9. Demo and submission checklist

### 9.1 Recommended live demo narrative

| Act | Buyer action | What it proves |
|---|---|---|
| 1 | Describe procurement needs, import 30 items, modify a term and publish | Real RFx co-pilot and structured persistence |
| 2 | Invite five suppliers and simulate incoming heterogeneous files | Flexible submission, real raw sources, explicit simulated plumbing |
| 3 | Process raw files; inspect a PDF footnote, angled image and terse email | Genuine extraction and useful uncertainty handling |
| 4 | Resolve an important exception and inspect USD/per-100 conversion | Transparent commercial normalization and human review |
| 5 | Open questionnaire; inspect expired certificate and eligibility | Price is not the sole award criterion |
| 6 | Ask cheapest qualified complete single supplier; then cheapest qualified split | Real calculated results, not scripted Q&A |
| 7 | Ask for 60% concentration cap or another supported change; show chart/table | Dynamic constraints and trade-offs; infeasibility handled honestly |
| 8 | Inspect source lineage and export recommendation | Defensible award decision and traceable data |
| 9 | Change an input or upload unseen source; ask again | Data and model behaviour are genuinely dynamic |

Suggested analyst prompts (do not hardcode answers):

1. Which qualified suppliers cover all 30 items, and which has the lowest comparable annual cost?
2. Which supplier is missing items, and what are the unresolved costs for the others?
3. Show the five lines with the largest eligible price spread and the source evidence for the largest one.
4. What is the cheapest whole-line split among qualified suppliers? Show allocation and savings against the comparable historical baseline.
5. What changes if no supplier receives more than 60% of awarded spend? Explain trade-offs or infeasibility.
6. How sensitive are relevant USD offers to a 5% FX increase? Which assumptions are used?
7. Why is the low-priced but quality-failed supplier excluded? Show the relevant question and documentary finding.
8. Export the recommended allocation and its assumptions to Excel.

### 9.2 Release checklist

- [ ] Actual prototype starts from documented instructions; local frontend uses port 5174.
- [ ] Runtime API model accessible; billing/limits reviewed; no keys in repository or frontend.
- [ ] Fresh isolated demo reset works; source fixtures retained; original 30-line requirements and five suppliers visible.
- [ ] Live extraction and analyst paths tested, not mocked; actual results and known limits available.
- [ ] All critical normalization, eligibility, solver and approval tests pass.
- [ ] Real unseen/mutated input can change result; source evidence and uncertainty visible.
- [ ] Export opens and totals reconcile; stale scenario approval blocked.
- [ ] Demo data clearly synthetic; confidential assignment and secrets not publicly published.
- [ ] Recorded analyst walkthrough reflects actual application execution.
- [ ] One-page note explains decisions, exclusions, risks and measured evidence.
- [ ] Evaluator access/permissions and tested release commit verified.

### 9.3 One-page decision note outline

**Problem and scope:** why vendor-flexible response intelligence matters. **Three product decisions:** source-backed extraction with abstention; deterministic calculations and policy-based qualification; tool-driven conversational analysis with versioned optimization. **Trade-offs:** simulated email, whole-line award, fixed approved FX, limited solver constraint scope, no production integrations or independent certificate authentication. **Evidence:** actual test results and concrete failure-handling examples, with dataset size and limitations. **Next step:** what would be validated with real procurement teams before production use. Keep this to one page; the prototype and recording carry implementation detail.

---

## 10. Risk register and open decisions

| ID | Risk / unresolved decision | Mitigation / next action | Suggested owner |
|---|---|---|---|
| R01 | Current repository and Phase 6/7A/7B results not independently inspected | Audit actual code, reports and baseline tests before claiming completion | TL + QA |
| R02 | API runtime model, access, limits and costs not verified in this document | Capability smoke tests; bounded retries, cost monitoring and explicit failure states | AI + REL |
| R03 | Parallel contributors modify shared schemas or migrations | Freeze contracts, assign integration reviewer, isolate databases and coordinate changes | TL |
| R04 | Extraction appears accurate only on fixture layouts | Independent unseen/mutation tests, actual format metrics, runtime truth isolation | QA |
| R05 | LLM silently misreads critical price or invents evidence | Source validation, review states, independent critical error evaluation | AI + QA |
| R06 | Unclear product weight, freight, duties or tax basis prevents comparability | PO approves conversion/effective cost policy; block unresolved delivered costs | PO + BE |
| R07 | Conditional discount, capacity or MOQ semantics incorrectly optimized | Explicit scope/operator/unit/period; supported solver formulation or visible exclusion | PO + BE |
| R08 | Quality claim treated as independently authenticated | Separate claim, evidence consistency, policy result and authentication | PO + AI |
| R09 | Incomplete offer wins on lower partial cost | Full-basket comparison coverage gate; whole-line solver validity checks | BE + QA |
| R10 | Assignment timeline or team availability unknown | Confirm deadline, capacity and priority; scope advanced P1 features accordingly | PO |
| R11 | Hosted storage/credentials or public API exposure | Prefer stable local demo first; gate any hosted deployment and use persistent storage | REL |
| R12 | Original assignment is confidential | Keep GitHub private; share only authorized materials and synthetic fixtures | PO + REL |
| R13 | Actual fixture names/specifications differ from proposed baseline | Reconcile existing manifest; do not rewrite working data just to match this document | PO + QA |
| R14 | User-facing outputs conflate extracted, checked, qualified and approved | Separate state models and evidence-first UI; review every award path | FE + PO |

**PO decisions to confirm before Phase 8:** approved comparison cost basis and tax policy; FX rate/source/date; applicable verified weight; technical tolerance and mandatory qualification criteria; capacity/MOQ measurement basis; historical carry-forward authority; line-level vs supplier-level restrictions; whether conditional discounts are solved or explicitly excluded. Before Phase 15: confirm repository access, hosting requirement, submission deadline and authorized sharing. Record actual decisions in `PRODUCT_DECISIONS.md`.

---

## 11. GitHub issue and handoff templates

### 11.1 Issue template (copy into each GitHub issue)

```markdown
## Work package
ID: P07C-03
Phase: 7C — PDF quotation intelligence
Priority: P0
Owner: TBD
Reviewer: TBD
Dependencies: P07A-02, P07C-01, P07C-02

## Business objective
Extract table and footnote facts from actual supplier PDFs without inventing missing lines.

## In scope
- Real semantic extraction using shared schema.
- Capture price and conditional discount scope/threshold with source evidence.
- Preserve partial extraction and conflicting observations.

## Out of scope
- Final SKU mapping, landed-cost normalization and award optimization.

## Acceptance criteria
- [ ] Actual source PDF processed through live API.
- [ ] 27 actual source lines extracted; no fabricated remaining lines.
- [ ] Conditional discount retained with correct scope and source.
- [ ] Modified/unseen input tested; Excel regression passes.

## Implementation notes
Reuse existing services; do not introduce duplicate schemas or change frontend port.

## Test evidence
Paste actual commands, outcomes, run IDs and live vs mock distinction.

## Known limitations / risks
Record remaining failures, decisions and blockers.

## Definition of done
Code reviewed, tests passed, docs updated, PR linked, no secrets committed.
```

### 11.2 PR template

```markdown
## Summary
Work package IDs and business outcome:

## Changes
Affected files/services, API/schema/migration changes:

## Verification
- [ ] Baseline and focused tests run.
- [ ] Relevant regression suite and frontend build run.
- [ ] Live AI tests run where required (or blocker explicitly recorded).
- [ ] Source evidence and commercial rules preserved.
- [ ] No hardcoded extraction/analyst/award answers.
- [ ] No credentials, real private data or local DB committed.

Actual test commands and results:
Manual verification steps:
Screenshots/recording if UI changed:

## Risks and decisions
Known limitations, migration/rollback instructions, integration impact:

## Handoff
Updated docs/status, linked issue, next phase dependencies:
```

### 11.3 Phase completion report template

```markdown
# Phase X — Implementation / Exit Report

- Status: Not started / In progress / Blocked / Review / Verified complete
- Owner and reviewer:
- Commit / PR:
- Scope delivered and work package IDs:
- Prerequisite checks:
- Actual test results (commands, pass/fail counts):
- Actual live AI evaluation (model, fixture, run ID, denominators, results):
- Manual buyer journey verified:
- Data/schema/API changes and migration notes:
- Known defects, unsupported cases and blockers:
- Product decisions and rationale:
- Next phase handoff contract:
- Readiness: Go / No-Go (with reason)
```

### 11.4 Standard Codex execution prompt for a work package

```text
Implement work package [ID] from docs/PHASED_EXECUTION_PLAN.md.
Read AGENTS.md, relevant PRD/business rules, existing implementation, previous phase reports and tests before making changes. Inspect the actual repository; do not assume the proposed architecture is already implemented.
Preserve the existing stack, working workflows and frontend port 5174. Reuse shared schemas and services. Keep scope limited to the issue and coordinate any shared contract or migration change.
First identify the current behaviour, proposed implementation, affected files and acceptance checks. Then implement incrementally and run actual tests, including relevant regression and live AI tests when required.
Do not fake extraction, tool results, reasoning, financial calculations, tests or award answers. Preserve original sources, evidence, explicit uncertainty and audited corrections. Do not read ground-truth fixtures from runtime code or expose secrets.
Report changed files, real test outcomes, manual verification, known limitations, decisions and next dependencies. Update the phase report and build plan. Stop at the agreed work-package boundary.
```

---

## Immediate next action

1. Add this document to the private GitHub repository under `docs/PHASED_EXECUTION_PLAN.md` (or reconcile with the existing build plan).
2. Review the current repo and confirm the status of Phase 6, 7A and 7B using their actual exit reports and tests.
3. Create GitHub issues for P07C–P07F, assign contributors/reviewers, freeze shared extraction contracts, and agree on merge order.
4. Integrate and run 7G plus Phase 7 exit audit before relying on extracted values for Phase 8 financial decisions.
5. Continue through Phase 15 using the exit gates, not merely the completion of generated code.

**Guiding principles:** Read anything. Assume nothing. Preserve original evidence. Calculate deterministically. Explain uncertainty. Keep the buyer accountable for the award.
