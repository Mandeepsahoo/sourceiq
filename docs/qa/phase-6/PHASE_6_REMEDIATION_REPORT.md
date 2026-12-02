# Phase 6 release blocker remediation

December 2, 2026 · Targeted retest following the independent release audit. The original 630-scenario audit and its results remain available. This retest covers the remediated defects and the existing regression suites. [Independent release audit](PHASE_6_UAT_REPORT.md)

| Finding | Remediation and verification |
| --- | --- |
| P6-AUD-01 · Buyer-only information in supplier packages | Buyer-only notes and broader annual demand stay out of the issued supplier projection. Readiness blocks recognized private text in supplier-facing fields. Preview, dispatch and outbound downloads recheck historical versions. A clone produced five verified packages without private terms. The working v2 historical evidence remains stored. |
| P6-AUD-02 · TC-503 attribution | The buyer explicitly accepted the canonical synthetic `SYN-BUYER-30_requirements.xlsx` as the replacement release source. Its `Buyer Requirements` sheet contains 30 unique rows and 588,000 finished cartons. SHA-256 `936e4771fe85eed65b544d4661910d2f10f2c4be3e889673ad74943919eef482`. The historical original and filename remain unavailable. |
| P6-AUD-03 · Golden procurement baseline | Working draft v3 uses the approved terms and four mandatory qualifications. It has zero readiness blockers. An isolated copy was published as v4, with five matching simulated supplier packages. Buyer publication of the working revision remains pending. |
| P6-AUD-04 · Failed supplier retry | A synthetic third-supplier failure preserved four successful sends, one failure with an attempt and reason, and the same invitation across restart and retry. A batch replay added zero outbox entries. |
| P6-AUD-05 · Published co-pilot | Read-only review uses the issued version and matching invitation facts without mutation tools. Live OpenAI returned the annual and estimated contract volumes for a standalone synthetic RFx. Published conversational edits remain blocked. |
| P6-AUD-06 · Unresolved scope | Draft readiness checks supported units, explicit unresolved requirements, recognizable conflicts in text and typed allocations. Structured shares must total 100%. A recorded blocker prevents publication. |
| P6-AUD-07 · Clearing the deadline | Clearing a cutoff persists `null`, restores the readiness blocker and prevents issuance. Omitting the field preserves the saved value. |
| P6-AUD-09 · Duplicate buyer SKU | Duplicate case-insensitive codes fail before any writes. The regression also verifies that removing a SKU linked to historical spend is rejected with an actionable message. |

## Golden RFQ verification

The working record is event `b4521465-3d12-4a96-b5b1-5db8d3231f18`, draft `27a0d910-e531-40d3-bb51-7c9933b00b70`, version 3. A read through the port 5174 proxy returned 30 lines, four mandatory questions and zero publication blockers. The working browser displayed Buyer-only notes, the 18-month duration and all three warehouse allocations. The original v2 snapshot, invitations, mailbox and document references matched their pre-change fingerprint.

- All five rehearsal packages preserved all 30 source SKU codes, descriptions, dimensions, annual quantities, UOMs and technical specifications. Source worksheet and row references remained on the working draft. Updated delivery instructions require direct warehouse delivery.
- The quote basis is 588,000 cartons annually and 882,000 estimated over 18 months from 1 January 2027. The response deadline is 15 December 2026 at 17:00 IST (11:30 UTC). INR is the base currency, USD quotations are accepted and payment is Net 60.
- Gurugram gets 235,200 cartons (40%), Bhiwandi 205,800 (35%) and Hyderabad 147,000 (25%). The rehearsal reconciled each SKU's indicative site quantities to its original annual quantity. Monthly purchase orders drive actual demand. The terms preserve seven-calendar-day delivery, fixed pricing, separate GST and site freight, and partial and geographical split awards.
- Ten questions include four mandatory criteria covering ISO 9001 certification, product quality test reports, emergency-order capability and physical samples. The sample question replaces years of experience.
- Buyer-only context records 1,200,000 pieces of broader annual demand and 612,000 pieces outside this RFQ. The prior INR 4 crore figure remains buyer context pending scope confirmation. No RFQ budget was derived or sent to suppliers.

The verified SQLite backup is `backend/data/backups/sourceiq-pre-phase6-remediation-20261202-135939-463344.db`. `PRAGMA quick_check` returned `ok` and the foreign-key check found zero violations.

## Test results

- Pytest on an isolated source and fixture copy completed with **88 passed** and one Starlette/httpx deprecation warning. Running the suite in place encountered a workbook locked by Excel, so the final suite ran against isolated fixture files.
- TypeScript and Vite completed the production frontend build. The final disposable browser replay passed **15 checks**. The browser driver canceled the native Save dialog. The same visible download link returned bytes that matched the source SHA-256 and survived a backend restart.
- The real OpenAI Responses API (`gpt-5.4-mini`) reviewed an isolated synthetic draft and issued RFx. The final issued answer returned the saved SKU, 111 annual units, the 222-unit contract estimate, zero invitations, and no real email dispatch. The saved conversation was unchanged. Automatic approval review rejected sending Golden data to the provider, so the Golden package rehearsal ran locally and the live check used a fabricated one-SKU RFx.

## Release decision and manual check

The working Golden revision is ready for buyer publication review. Open the saved corrugated packaging event on port 5174. Review Scope, Line items, Questionnaire and Terms, then select **Review & publish** to inspect the supplier-facing content. The working revision requires explicit confirmation before it becomes the new issued baseline.

P6-AUD-08 (issue date in the downloadable terms) and P6-AUD-10 (wrap and width for long XLSX specifications) remain open at P2. The private-text guard recognizes explicit disclosures, and buyer review remains necessary for unlabeled sensitive prose. The five original synthetic supplier response fixtures remain scoped to the original demo requirements. Use manual response intake for the revised Golden RFQ and preserve version and document IDs for downstream processing. Phase 7 development has not started.
