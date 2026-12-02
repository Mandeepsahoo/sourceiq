# Phase 6 defect register

The original findings below retain their status at the independent audit cutoff. The subsequent fixes, targeted retests and current release decision are recorded in the [Phase 6 remediation report](PHASE_6_REMEDIATION_REPORT.md). The test-case CSV preserves the original outcomes.

## P0 release blockers

### P6-AUD-01 — Internal commercial information reaches simulated supplier packages

- **Module and preconditions** — Issued package generation. In an isolated issued RFQ, save an internal-only budget, negotiation note or buyer instruction in the commercial field.
- **Reproduction** — Dispatch a confirmed simulated invitation and open `commercial-terms.txt` in its outbox. Also inspect the five existing simulated Golden packages copied from the original outbox.
- **Expected and actual** — Private data stays in the buyer workspace unless explicitly approved for disclosure. Five of five Golden files included the internal INR 4 crore budget. The isolated IT package reproduced the budget, negotiation strategy and buyer note. The simulator used only `.invalid` recipients.
- **Root cause and impact** — The exporter interpolates the full `commercial_terms` into the attachment. The published model has no independent buyer-only and supplier-approved commercial fields. A buyer may release internal price ceilings or negotiation intent.
- **Recommended remediation** — Store buyer-only fields separately, generate attachments from an explicit supplier-approved field set and add a disclosure check over each generated file. Validate any refreshed package against its issued version before dispatch.
- **Regression** — D28, E25, I18, P01–P03, P30. [Invitation reconciliation](PHASE_6_SUPPLIER_INVITATION_RECONCILIATION.csv) · [Exporter](../../../backend/app/supplier_mail.py)

### P6-AUD-02 — Original buyer workbook attribution blocked

- **Category** — Release evidence dependency.
- **Reproduction** — Compare retained Golden attachment bytes, Git fixture, workspace candidate workbook identities and the prior TC-503 recovery log.
- **Expected and actual** — Recover independent bytes and worksheet lineage for the historical original buyer workbook. The retained buyer attachment equals the generated `SYN-BUYER-30_requirements.xlsx` by SHA-256. No independent original or original filename was recoverable. The Aster Vale workbook remains supplier evidence.
- **Impact and remediation** — The audit can independently reconcile the synthetic control. Original-source acceptance still requires the original file or an explicit documented replacement decision that changes the release criterion. Keep the synthetic result and original status visible.
- **Regression** — B15–B18, E11–E15. [Golden baseline](audit-evidence/golden-baseline.json) · [Earlier recovery evidence](../phase-5/evidence/tc503/source-recovery.txt)

### P6-AUD-03 — Issued Golden v2 does not meet the approved procurement baseline

- **Module and preconditions** — Working Golden v2, read-only. Compare approval details with issued API, original package files and persisted buyer records.
- **Expected and actual** — The issued baseline should identify 588,000 cartons annually, 882,000 estimated over 18 months, 15 December 17:00 IST, Net 60, Hyderabad and the approved 40/35/25 allocation, and four mandatory criteria. The issued record preserves 30 source rows and 588,000 cartons but retains 12 months, Net 45, Bengaluru, 10 December 18:00 IST, and two mandatory criteria. The 1,200,000 figure lacks approved broader-demand context. Annual/contract split and site allocations are missing from issued terms.
- **Root cause and impact** — Existing buyer-facing data carries the earlier commercial brief. The package faithfully reproduces that stored version. Using it for this procurement could give vendors an incorrect pricing basis, deadline and delivery scope.
- **Recommended remediation** — Authorize a new Golden revision, preserve original annual SKU quantities, explicitly approve revised commercial and qualification details, then reconcile the exact package before distribution.
- **Regression** — D11–D20, D25, G14, W22–W24. [Golden baseline](audit-evidence/golden-baseline.json) · [30-row reconciliation](PHASE_6_RFQ_RECONCILIATION.csv)

### P6-AUD-06 — Critical buyer inconsistencies remain publishable

- **Module and reproduction** — In separate complete drafts, save unresolved competing annual quantities, conflicting technical requirements, an unrecognized UOM, or combined site allocations of 120%. Review and explicitly request publication on each draft.
- **Expected and actual** — Critical unresolved information should be held for clarification under the acceptance brief. Each case showed zero blockers and returned HTTP 200 when published. The unresolved-quantity case meets P0 impact. The other cases also require business-rule decisions.
- **Root cause and impact** — Readiness checks presence, line quantity positivity, specifications, currency and chronology. UOM membership, explicit unresolved ambiguity and allocation totals have no deterministic validation at issue time. Invalid scope can reach the supply base.
- **Recommended remediation** — Add typed quantity basis, unresolved-item flags and allocation validation, with a documented UOM policy. Keep any AI classification separate from deterministic publish checks.
- **Regression** — C10, C12–C14. [Independent API evidence](audit-evidence/independent-api.jsonl)

### P6-AUD-09 — Duplicate existing buyer SKU silently overwrites the earlier value

- **Module and reproduction** — Existing draft with SKU `Q-01`. Submit a normal draft update containing two `Q-01` rows at quantities 4 and 5.
- **Expected and actual** — The buyer receives an explicit duplicate validation or resolution. HTTP 200 returned one stored row at 5. The first submitted row disappeared.
- **Root cause and impact** — The manual patch applies each incoming row to the same existing keyed record. The database only sees the final row, so uniqueness alone cannot catch the discarded input. Published quantities could differ from the buyer's intent.
- **Recommended remediation** — Validate incoming draft SKU uniqueness before mutating any rows, with precise code and row feedback; cover atomic rollback and the import/manual editing distinction.
- **Regression** — C11. [Independent API evidence](audit-evidence/independent-api.jsonl) · [Draft implementation](../../../backend/app/rfx_copilot.py#L535)

## P1 high defects

### P6-AUD-04 — Multi-supplier failure loses independent failed-invitation state

- **Module and reproduction** — On a disposable issued IT event, request five simulated invitations and inject a recoverable failure for the third supplier. Refresh the tracker, then exercise separate calls for the four working suppliers and the recovered supplier.
- **Expected and actual** — The requested recovery journey retains four successes and one failed invitation with a reason and retry history. The batch returned HTTP 503 and persisted zero success or failure rows. Separate requests successfully produced four, then one. A five-recipient replay created zero new invitations and the snapshot remained unchanged.
- **Root cause and impact** — Dispatch writes the entire selection in one transaction. A provider exception rolls back the complete batch, including per-supplier state and audit. The observed alternative is safe but leaves the buyer to determine who failed and how to retry.
- **Recommended remediation** — Persist one supplier-scoped attempt/outcome per logical invitation and expose retry eligibility and reasons. Keep successful recipients idempotent; make the safe alternative explicit until changed.
- **Regression** — K07, K14–K16, L01, L26, N09, Q08–Q10. [Failure/recovery evidence](audit-evidence/failure-recovery.json) · [Dispatch implementation](../../../backend/app/distribution.py#L248)

### P6-AUD-05 — Published co-pilot cannot answer read-only RFQ questions

- **Module and reproduction** — On a separate published RFQ, submit a read-only summary and invitation-status question through the co-pilot message route.
- **Expected and actual** — A summary uses the immutable published version and persisted invitation status. The request returned HTTP 409 before reaching OpenAI. Attempts to modify issued requirements also returned 409, and the snapshot did not change.
- **Root cause and impact** — The existing draft-only guard applies to published conversation requests irrespective of their intent. The supplied audit requires published summaries. The buyer can inspect the snapshot and tracker separately.
- **Recommended remediation** — Provide a write-disabled query path over issued snapshots and scoped invitation facts with no publish or mutation tools.
- **Regression** — S02, S05, S06, S11, S24, S27. [API observations](audit-evidence/independent-api.jsonl) · [Published guard](../../../backend/app/rfx_copilot.py#L226)

### P6-AUD-07 — Explicitly clearing a saved cutoff silently keeps the earlier date

- **Module and reproduction** — Save a future cutoff on an isolated draft. Submit a normal draft update with its deadline explicitly cleared. Confirm publication.
- **Expected and actual** — The date clears and missing-cutoff readiness returns, or the API rejects clearing explicitly. The write returned HTTP 200, preserved the prior cutoff, and publication returned HTTP 200. A draft that never had a deadline was correctly blocked.
- **Root cause and impact** — The draft patch treats an explicit null like an omitted field. A buyer can issue an earlier deadline after attempting to remove it.
- **Recommended remediation** — Distinguish absent and explicitly null in the patch; persist a clear or return a field-level rejection and test that the blocker reappears.
- **Regression** — C07 control and C23. [Independent API observations](audit-evidence/independent-api.jsonl) · [Draft deadline handling](../../../backend/app/rfx_copilot.py#L505)

## P2 improvements

- **P6-AUD-08 — Issue date omitted from supplier terms.** The downloadable terms identify the event, version and deadline but omit the publication date. Add the frozen issue timestamp. E07. [Independent API evidence](audit-evidence/independent-api.jsonl)
- **P6-AUD-10 — XLSX hides long specifications on first open.** A 2,680-character test specification round-tripped exactly, with a default-width unwrapped column. Give long descriptive columns suitable widths and wrapping without modifying the data. E28/E30/E32. [Workbook check](audit-evidence/boundary-evidence.jsonl)
