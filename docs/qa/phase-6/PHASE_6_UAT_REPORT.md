# SourceIQ Phase 6 independent release audit

**Decision — NO-GO.** Phase 6 implements immutable publication, versioned simulated dispatch, native supplier intake, evidence storage and a typed extraction handoff. The audit reproduced disclosure of internal commercial information, publishable unresolved quantity/technical scope, a silent duplicate-SKU overwrite and a mismatch between the approved procurement baseline and the issued Golden RFQ. Original-source reconciliation remains blocked. The working Golden RFQ was fingerprinted before and after the API audit and remained unchanged.

## Coverage and execution

<!-- coverage:start -->

630 scenarios identified; 613 applicable. 463 executed, 385 passed, 78 failed, 10 blocked, 17 not applicable and 140 not executed. Execution coverage **75.5%**. Pass rate among executed **83.2%**.

Applicable P0 cases **198**. Executed **190 (96.0%)**; **146 passed**, **44 failed**, **8 blocked**, and **0 not executed**. The P0 acceptance target was 100% executed and passed.

| Suite | Total | Executed | Pass | Fail | Blocked | N/A | Not run | Release impact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A — Environment, Application Startup and Configuration | 15 | 11 | 11 | 0 | 0 | 1 | 3 | Read-only and isolated startup verified; some launcher cases open |
| B — Phase 5 Regression Testing | 30 | 24 | 24 | 0 | 4 | 0 | 2 | Live core workflow passed; historical source blocked |
| C — RFQ Publication Readiness Validation | 30 | 25 | 19 | 6 | 0 | 0 | 5 | Readiness defects in semantic scope, deadline clear and duplicate SKU |
| D — Supplier-Facing RFQ Preview | 30 | 25 | 13 | 12 | 0 | 0 | 5 | Approved Golden terms and confidentiality fail |
| E — RFQ Document Generation and Export | 35 | 26 | 18 | 8 | 5 | 1 | 3 | 30 canonical rows preserved; original and budget gates fail |
| F — Supplier Master and Supplier Selection | 25 | 9 | 9 | 0 | 0 | 0 | 16 | Synthetic supplier selection verified; contact-policy gaps untested |
| G — RFQ Publication and Buyer Approval | 30 | 26 | 24 | 2 | 0 | 1 | 3 | Buyer approval, cancel and rollback verified |
| H — RFQ Versioning and Published Snapshot Integrity | 24 | 21 | 20 | 1 | 0 | 1 | 2 | Issued version and amendments preserved |
| I — Supplier Invitation and Distribution | 35 | 30 | 26 | 4 | 0 | 0 | 5 | Five simulated recipients; confidentiality failed |
| J — Supplier-Facing Experience | 28 | 23 | 14 | 9 | 0 | 2 | 3 | Preferred formats verified; approved terms failed |
| K — Invitation Status Tracking | 20 | 16 | 12 | 4 | 1 | 1 | 2 | Partial failure status unavailable |
| L — Distribution Failure Handling, Retry and Idempotency | 30 | 24 | 18 | 6 | 0 | 0 | 6 | Whole batch rolled back; safe manual workaround demonstrated |
| M — Response Deadline, Timezone and Expiry | 18 | 12 | 12 | 0 | 0 | 0 | 6 | UTC conversion and boundary verified; Golden cutoff differs |
| N — RFQ Lifecycle and State Management | 22 | 17 | 16 | 1 | 0 | 1 | 4 | Publish transitions safe; partial failure display absent |
| O — Database Integrity, Persistence and Relationships | 35 | 31 | 29 | 2 | 0 | 0 | 4 | Relationships and scoped persistence observed |
| P — Confidentiality, Authorization and Security | 35 | 20 | 15 | 5 | 0 | 7 | 8 | Internal buyer information disclosed in supplier artifacts |
| Q — Audit Trail and Procurement Accountability | 20 | 15 | 12 | 3 | 0 | 2 | 3 | Publication/dispatch logged; failed attempts missing |
| R — API and Integration Contract Testing | 32 | 23 | 21 | 2 | 0 | 0 | 9 | Version linkage works; partial outcome gap |
| S — AI Co-pilot and Published RFQ Behaviour | 28 | 20 | 14 | 6 | 0 | 0 | 8 | Live draft AI works; published summary blocked |
| T — Frontend, Browser and UX Testing | 40 | 18 | 15 | 3 | 0 | 0 | 22 | Browser core confirmed; native save capture limited |
| U — Performance, Reliability and Scalability | 25 | 11 | 11 | 0 | 0 | 0 | 14 | Local subset within measured targets |
| V — Cross-RFQ Isolation and Multi-Event Behaviour | 18 | 14 | 14 | 0 | 0 | 0 | 4 | Observed event/version isolation within buyer workspace |
| W — Readiness for Subsequent Quotation Processing | 25 | 22 | 18 | 4 | 0 | 0 | 3 | Handoff linked; quantity and geography gates remain |

<!-- coverage:end -->

All 84 existing pytest cases passed on a disposable copy of the current backend. The frontend TypeScript/Vite build passed. The fresh Phase 6 synthetic browser replay passed 15 recorded checks, and the real-provider Phase 5 browser replay passed 33 recorded checks. These are supporting test-run counts. The traceability totals above use only scenarios mapped to case-specific evidence. [Backend](audit-evidence/backend-results.txt) · [Frontend](audit-evidence/frontend-build.txt) · [Phase 6 browser](audit-evidence/phase6-browser-replay.txt) · [Live Phase 5 browser](audit-evidence/live-phase5-browser.txt)

## Golden reconciliation and publication

The published Golden v2 contains 30 distinct SKU rows totaling **588,000 finished cartons**. All 30 rows matched the retained canonical workbook, historical draft, published SQLite rows, issued JSON and actual supplier XLSX. There were zero missing, duplicate or fabricated rows against the canonical control. The known buyer attachment has the same SHA-256 as the generated `SYN-BUYER-30_requirements.xlsx`. The historical original buyer workbook and its original filename remain unrecovered. [Source-to-artifact reconciliation](PHASE_6_RFQ_RECONCILIATION.csv) · [Read-only baseline](audit-evidence/golden-baseline.json) · [Workbook attribution](audit-evidence/source-provenance.txt)

| Approved Golden input | Observed in issued v2 |
| --- | --- |
| 588,000 annual / 882,000 estimated over 18 months | 588,000 in original line quantities. No explicit annual RFQ basis or 882,000 contract-period estimate. |
| Broader demand 1,200,000; out-of-scope annual balance 612,000 | Terms present 1,200,000 annual pieces without scope distinction, and the 612,000 exclusion is absent. |
| 18 months starting 1 January 2027 | Start matches. Duration is 12 months. |
| 15 December 2026 at 17:00 IST | 10 December 2026 at 18:00 IST, stored as 12:30 UTC. |
| Gurugram 40%, Bhiwandi 35%, Hyderabad 25% | Gurugram, Bhiwandi and Bengaluru. No approved allocation instructions. |
| INR, alternative USD, Net 60 | INR and USD match. Net 45 persists. |
| 10 questions, four mandatory qualifications | Ten questions, two mandatory. |
| Separate GST and freight by site, fixed prices, seven days and monthly delivery, partial and geographic split | Separate GST/freight, fixed prices, monthly delivery within seven days, partial and generic split are recorded. Site freight and geographic award terms are not explicit. |
| Buyer budget excluded unless approved | All five simulated terms files contained the internal INR 4 crore text, without a disclosure control. |

Independent approval tests rejected false confirmation and stale draft revisions, prevented duplicate publication under concurrent requests, and blocked direct manual and conversational writes after issue. A controlled SQLite publication failure left the entire draft intact. A draft without a cutoff was blocked. Clearing an existing cutoff returned success while retaining the old value, and contradictory quantity, specifications and allocation text could be published without a blocker. The full Golden journey fails the approved-business, original-source and confidentiality gates even if the simulated transport completes successfully. [Independent API evidence](audit-evidence/independent-api.jsonl) · [Rollback evidence](audit-evidence/boundary-evidence.jsonl) · [Golden browser evidence](audit-evidence/golden-browser-replay.txt)

The Golden browser rehearsal retrieved v2, cancelled the first publication review, then published a separate v4 in the disposable clone. A rapid double click on confirmed dispatch created five logical simulated invitations. The browser and API recovered the same v4 and five outbox messages after real frontend and backend restarts and reopening the browser. These are transport and persistence results. The rehearsal retained the Golden business discrepancies rather than editing them away. [Publication cancel](audit-evidence/golden-publication-cancelled.png) · [Five simulated invitations](audit-evidence/golden-five-simulated.png) · [Outbox after restart](audit-evidence/golden-outbox-after-restart.png)

## Supplier distribution, recovery and follow-on intake

The five pre-existing simulated Golden v2 invitations and actual recipient artifacts were inspected in a copied database/object store. Exactly five intended `.invalid` recipients, five logical records, zero added duplicates on repeated dispatch, and zero unintended recipients were observed. Actual external deliveries during QA were zero. The synthetic browser and registry verified the five original quote formats, retaining original attachments and preserving the correct version, supplier, event and questionnaire relationship for Phase 7. A later extraction service can use these references. The current issued Golden lacks structured annual/contract quantity and location allocation readiness for normalization. [Supplier reconciliation](PHASE_6_SUPPLIER_INVITATION_RECONCILIATION.csv)

An injected third-supplier failure returned HTTP 503. The batch left zero successful and zero persisted failed invitations. Reissuing four separately preserved those four records when the fifth call failed. After recovery, the targeted fifth dispatch succeeded; replaying the entire selection did not resend anything. The RFx snapshot was unchanged and five recovered records survived reopen. This establishes a safe manual workaround. The mandatory four-success/one-failed tracking and retry journey has an open gap. [Failure evidence](audit-evidence/failure-recovery.json)

## AI, confidentiality and performance

Fresh Phase 5 provider verification recorded 20 real Responses API calls on the unchanged runtime model. The configured Phase 5 co-pilot handled the detailed brief, explicit upload send, scoped edits, stored-context review and 30-row canonical import. The original workbook remains unavailable. A read-only inquiry on a published RFQ returned HTTP 409 before reaching the provider. The scoped files, sources, outbound recipients and production bundle were independently inspected for confidentiality controls. Larger 50- and 100-line disposable RFxs completed publication and dispatch; these are local samples rather than production load bounds. [AI report](PHASE_6_AI_REGRESSION_REPORT.md) · [Security review](PHASE_6_SECURITY_REVIEW.md) · [Performance report](PHASE_6_PERFORMANCE_REPORT.md)

## Required remediation and exit decision

1. Prevent unauthorized commercial disclosure before dispatch. Reject duplicate buyer SKU updates atomically and block issue of unresolved quantities or other critical scope.
2. Resolve original-workbook provenance or obtain explicit acceptance of a replacement control, then issue and reconcile an authorized Golden revision with the correct dates, terms, qualifications and volume basis.
3. Add supplier-scoped failed-attempt history and bounded targeted retry, support published read-only summaries, and make cutoff clearing explicit.
4. Retest the blocked and unexecuted mandatory cases and the full failure/recovery journey. Confirm explanation, rendering and artifact usability gaps based on the recorded register.

**NO-GO — Phase 6 contains unresolved release blockers.** Production fixes and Phase 7 development remain pending approval. [Defect register](PHASE_6_DEFECT_REGISTER.md) · [Planning and methodology](PHASE_6_TEST_PLAN.md) · [Traceability](PHASE_6_REQUIREMENT_TRACEABILITY_MATRIX.csv) · [Full execution register](PHASE_6_TEST_CASES.csv) · [Evidence](audit-evidence/)
