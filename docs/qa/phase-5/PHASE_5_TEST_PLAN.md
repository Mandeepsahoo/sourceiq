# Phase 5 test plan

## Scope and release decision

Phase 5 covers buyer-side RFx drafting and internal publication readiness. The audit follows the Aerchain assignment, repository engineering rules, product and workflow documents, and the 314-case QA brief. The test boundary ends at the published RFx snapshot inside an isolated workspace. The acceptance gate requires every applicable P0 case to pass, zero open critical defects, successful historical blocker regressions, and a clean complete golden journey. Any failed, blocked, or unexecuted applicable P0 case prevents GO.

| Included capability | Audit boundary |
| --- | --- |
| Conversational RFx | Real OpenAI intent interpretation, field updates, missing and ambiguous requirements, questionnaire generation and modification, read-only review |
| Buyer-file import | Stage, remove, explicitly submit and recover one supported attachment at a time. Check spreadsheet mapping, row disposition, persistence and independent source comparisons. |
| RFx state | SQLite relationships, refresh, same-session service restart, event-list reopen, validation, approval gates, and version snapshot lineage |
| Local operational controls | Loopback startup and proxy, provider failure recovery, upload and field limits, attachment record association, read-only security review |
| Later sourcing phases | Supplier invitations and portal, vendor evidence extraction, bid normalization, comparison, optimization, and award execution fall outside Phase 5. |

Application rules and references are in [AGENTS.md](../../../AGENTS.md), [the Aerchain assignment](../../ASSIGNMENT.md), [architecture](../../ARCHITECTURE.md), [AI workflows](../../AI_WORKFLOWS.md), [data model](../../DATA_MODEL.md), [business rules](../../BUSINESS_RULES.md), [test plan](../../TEST_PLAN.md), and [build plan](../../BUILD_PLAN.md). The historical exit report supplies prior context. The dedicated UAT report records the current determination. [Historical exit report](../../../PHASE_5_EXIT_REPORT.md) · [Current UAT report](PHASE_5_UAT_REPORT.md)

The handover uses an earlier roadmap where conversational RFx is Phase 1 and Phase 5 means the analyst and award module. This audit uses Phase 5 as defined in the current QA brief, covering the completed buyer RFx work. [Engineering handover](../../../HANDOVER.md)

## Environment and data

- Audit date December 1, 2026, Asia/Kolkata. Repository branch was master at commit `17c7997c45909d814e51d3600a78d7c26ca2427d` with pre-existing Phase 5 working changes. The tests exercised the working implementation, including those changes.
- Working frontend was reachable on port 5174, the alternate localhost port 5173 also responded, and the backend answered on 8000. The configured working SQLite database was `F:sourceiqackenddatasourceiq.db`. Working services and database were read-only audit targets. State-changing tests used disposable SQLite databases and isolated loopback servers. Runtime model and credential presence were checked without displaying the credential. [Runtime summary](evidence/runtime-summary.json)
- Canonical buyer fixture `SYN-BUYER-30_requirements.xlsx` has the Buyer Requirements worksheet, one header and 30 procurement items. The historical TC-503 upload and its original filename were unavailable. The Aster Vale commercial offer is a synthetic supplier fixture used to test classification separately. New synthetic cases covered IT, safety equipment, incomplete requirements, duplicate/missing data, and failure handling. [Canonical workbook](../../../backend/fixtures/buyer_requirements/SYN-BUYER-30_requirements.xlsx) · [Synthetic supplier fixture](../../../backend/fixtures/source_documents/SYN-01_aster_vale_quotation.xlsx)

## Methods

1. Inspect application routes, business rules, schemas, prompts, persistence, fixture boundaries and available regressions.
2. Run the backend suite in an isolated snapshot of the current working implementation, then type-check and compile the current frontend into a temporary build directory.
3. Exercise real FastAPI requests and SQLite persistence independent of the browser. Inject bounded provider and database failures only into disposable runtime state. Verify both response and accepted state.
4. Drive the golden packaging journey in a real browser through isolated Vite and Uvicorn using the configured OpenAI model. Run separate browser checks without provider calls for outage, session continuity and interface details.
5. Repeat the high-risk AI scenarios on independent drafts. Grade structured assertions and exact source rows. Review exact narrative responses where a literal phrase matcher gave a false result. Retain provider IDs, response status, latency and usage.
6. Reconcile actual accepted rows against the original cells of the canonical buyer fixture, including SKU, description, quantity, UOM, full specifications, delivery requirements, worksheet and physical row. Count every independently enumerated source item.
7. Audit security controls using static source, local configuration, and ordinary validation and ownership tests. Active adversarial content, access outside the trusted local workspace, and external deployment validation were excluded from execution.
8. Consolidate the evidence in the case matrix. A repeat failure remains a failure for its case even if another execution passes. A missing historical artifact is Blocked. Out-of-scope mechanisms are Not Applicable. Unexecuted or partially exercised cases remain Not Run unless the actual result already conclusively fails the expectation.

## Suites

| Suites | Scope |
| --- | --- |
| A–D | Startup, conversational creation, RFx field accuracy, deadline and timezone validation |
| E–H | Conversational changes, supplier questionnaire, attachment lifecycle, workbook import |
| I–L | Import recovery and reconciliation, post-import edits, conversation context, persistence and reopen |
| M–Q | AI trust, inputs and local security, provider integration, browser UX, performance |

Executed-case details and evidence are in the [case matrix](PHASE_5_TEST_CASES.csv). A duration is recorded when measured at the relevant test layer. Shared or uninstrumented checks show “Not separately timed.” Reported build, injected-test, provider and user-turn timings are kept distinct.

## Acceptance evidence

| Gate | Evidence required |
| --- | --- |
| Product flow | Complete golden journey through initial RFx, authorized changes, 30-row import, accurate review and reopen. Three repeated live trials for the eight designated scenario types. |
| Data integrity | 30 unique correct rows, 100% critical accuracy and source-row reconciliation in the clean workbook, zero fabricated or duplicate items, and zero unintended RFx mutations. |
| Reliability | Verified database persistence, recoverable attachment and provider errors, and zero unhandled server errors in executed scenarios. |
| Regression | Historical scenarios have end-to-end and automated evidence where original inputs can be identified. Missing evidence stays blocked. |
| Release | All applicable P0 tests executed and passed, zero open P0 defects, and genuine model and completeness validation verified. No supplier communication is sent during QA. |

## Reproducing the audit

Run the scripts under [scripts](scripts/) with the repository virtual environment. `qa_api.py` and `qa_extended.py` use disposable databases and isolated provider faults. `qa_browser.py` runs the golden path and invokes the real configured provider. Its `--supplemental` and `--reopen-only` modes use loopback UI without paid calls. `qa_live.py` and `qa_targeted.py` make bounded paid calls on synthetic inputs. `qa_inspect.py` performs read-only checks. `qa_matrix.py` regenerates the CSV and counts from the recorded logs. Running tests again overwrites that script’s evidence and live outputs may differ.
