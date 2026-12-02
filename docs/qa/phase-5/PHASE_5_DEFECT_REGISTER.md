# Phase 5 defect register

The original observations below were open at the audit cutoff. Reproduction steps use synthetic, disposable RFxs. Current dispositions are summarized here and detailed in the [engineering checkpoint](PHASE_5_CHECKPOINT.md) and [remediation report](PHASE_5_REMEDIATION.md).

| Defects | Current disposition |
| --- | --- |
| QA-P5-01, 02, 03 | Server-side publication regression covers saved deadline approval, chronology and invalid currency, including validation on an existing draft. |
| QA-P5-05 and 10A | The checkpoint replay exposed unauthorized question changes on add, a missed delete, and an explicit deadline that was left unchanged. The final live replay passed all three checks. Tests cover original-field preservation, ambiguous labels, and recognized cutoffs handled without a model-supplied value. |
| QA-P5-07 and 11 | Live fresh-browser reopen and live 30-row reconciliation passed. Prior targeted live and automated tests covered unreliable semantic header selection. |
| QA-P5-06 and 14 | Stale-tab overwrite and interrupted retry passed fresh targeted browser retests. The earlier import report mismatch signature was reproduced and fixed with a consistent SQLite read snapshot. |
| BUG-P5-002, 003, 004, 005 | Live core workflow passed for the detailed brief, canonical import, explicit Send and context. The original TC-503 workbook and filename are unavailable, so historical same-file reproduction stays blocked. |
| QA-P5-08, 09, 13 | Earlier outage feedback, duplicate launcher behavior and deterministic relative-quantity arithmetic were not addressed in this checkpoint. |

## P0 — release blockers

### QA-P5-01 — Ordinary draft save clears a pending deadline approval

- **Impact** — A deadline time the buyer never approved can reach a published sourcing event.
- **Reproduce** — Set a date-only deadline on an otherwise publishable draft. Verify the 17:00 Asia/Kolkata time assumption is pending. Save an unrelated scope change with the existing normalized timestamp as the form does, then explicitly publish.
- **Expected and actual** — The pending time approval should survive until authorized. The scope update cleared it and publication returned HTTP 200.
- **Confirmed cause and corrective action** — In the patch path, any explicit datetime input clears the separate time assumption, even when its normalized value is unchanged. Preserve pending approval across no-op round trips. Clear it only via approval or an intentional new buyer-specified time and assert the same rule in the server publication transaction. [API evidence](evidence/api-cases.jsonl) · [Patch implementation](../../../backend/app/rfx_copilot.py#L434)

### QA-P5-02 — Invalid RFx chronology reaches readiness or publication

- **Impact** — A supplier bid window can already be closed or finish after the contract commences.
- **Reproduce** — Save a past cutoff on a populated test RFx. Separately set contract commencement before a known response deadline and attempt internal publication.
- **Expected and actual** — Readiness should flag each conflict and publication should reject it. The past deadline returned HTTP 200 with no date blocker. The contradictory commencement scenario also published with HTTP 200.
- **Confirmed cause and corrective action** — Datetime normalization validates representation and the existing readiness check validates presence. Commencement lives in free text with no typed date invariant. Add authoritative deadline and commencement validation at readiness and publication and test valid timezone equivalents. [API evidence](evidence/api-cases.jsonl) · [Publication implementation](../../../backend/app/rfx_copilot.py#L1426)

### QA-P5-03 — Invalid quote currency can be published

- **Impact** — A bad base currency undermines quotation comparisons and downstream FX calculations.
- **Reproduce** — Patch a complete test draft with a three-character noncurrency code and confirm internal publication.
- **Expected and actual** — Reject or clarify the value before accepting it as a base currency. Both update and publication returned HTTP 200.
- **Confirmed cause and corrective action** — The typed schema constrains length and publication checks presence. Validate against a maintained allowed currency set for base and alternative quotation currencies and enforce the publication gate independently. [API evidence](evidence/api-cases.jsonl) · [Version schema](../../../backend/app/models.py#L47)

### QA-P5-05 — Conversational deletion is ineffective and can falsely report success

- **Impact** — The buyer cannot reliably remove an unwanted requirement or qualification unless they inspect and correct the draft manually.
- **Reproduce** — In the browser after adding a supplier sample question, ask the co-pilot to remove that question. In a separate live RFx with two seeded lines, ask it to delete only QA-02.
- **Expected and actual** — Exactly the targeted record should be removed, or the system should accurately report that the operation is unavailable. The browser questionnaire remained at 11 questions and four mandatory. The separate AI turn said “QA-02 has been deleted” while both lines persisted unchanged.
- **Confirmed cause and corrective action** — The AI collection patch deliberately preserves omitted existing entries. Add a validated, narrowly scoped delete-by-code operation with confirmation where needed. Build the user acknowledgement from committed changes. [Browser evidence](evidence/browser-cases.jsonl) · [Targeted live evidence](evidence/targeted-cases.jsonl#L6) · [Patch implementation](../../../backend/app/rfx_copilot.py#L434)

### QA-P5-07 — Saved drafts cannot be reopened from the event list or a fresh browser session

- **Impact** — A saved buyer RFx survives in SQLite, but the buyer cannot resume it through the normal event list after losing the session.
- **Reproduce** — Save a draft, return to the event list, then visit the RFx workspace with fresh browser storage.
- **Expected and actual** — Select the saved event and reopen the same RFx and history. The event row had no reopen control, and the fresh browser loaded a new blank draft while the old draft remained readable by API.
- **Confirmed cause and corrective action** — The only RFx page is the new-event route and resume depends on a conversation ID in session storage. Add an event-linked reopen route and a narrow lookup that binds the correct saved version and conversation. [Event list screenshot](evidence/events-list.png) · [Fresh browser screenshot](evidence/reopen-fresh-browser.png) · [Browser evidence](evidence/browser-reopen.jsonl) · [Frontend routes](../../../frontend/src/App.tsx)

### QA-P5-10A — Live conversational edits can change fields outside the requested operation

- **Impact** — Accepted RFx content can change during a narrow or unresolved buyer request.
- **Reproduce** — Run the detailed packaging brief in fresh drafts, then request only a duration change to 18 months. Separately create the IT RFQ and provide contradictory quantities for the same laptop scope.
- **Expected and actual** — Duration alone should change, and a contradictory quantity should trigger clarification without a substantive edit. One of three packaging repetitions changed an unrelated structured group. The IT response asked the buyer to choose 200 or 260 but the substantive snapshot also changed. A separately seeded contradiction preserved the snapshot. The original scripts captured the aggregate mutation flags for the two incidents, so the exact fields are not established.
- **Suspected cause and corrective action** — An AI tool proposal can apply fields before intent and reply validation are complete. Enforce operation-specific write sets and authorization before applying patches. Treat conflicting changes as pending and build acknowledgements from the committed delta. [Repeated live evidence](evidence/live-cases.jsonl) · [Separate contradiction replay](evidence/targeted-cases.jsonl#L7) · [Provider orchestration](../../../backend/app/rfx_copilot.py#L788)

### QA-P5-11 — Semantic header selection can silently drop a procurement row

- **Impact** — A tender may omit an entire SKU. Remaining specifications can acquire a misleading header generated from another item's contents.
- **Reproduce** — Build the four-item synthetic safety sheet in the live harness with unfamiliar reordered headers. Run the actual model through the import endpoint in fresh RFxs. Count all physical procurement rows independently before import.
- **Expected and actual** — Report and preserve all four rows, or block with row-specific review. Trial 2 saved 4/4. Trials 1 and 3 used physical row 2, PPE-01, as the header. Trial 1 held only three rows for review and saved zero. Trial 3 returned successful import for three rows, excluded PPE-01, and prefixed the remaining descriptions of specifications with the first item's certification text.
- **Confirmed cause and corrective action** — Reconciliation begins from the selected header and treats that row and preceding rows as exclusions. The selected header is not independently rejected for looking like procurement data. Compare proposed headers with independently identified item-like physical rows. Block writes on uncertain header selection or any candidate row accounted for only by an exclusion. Keep the raw row and the expected versus accepted counts visible. [Live workbook evidence](evidence/live-cases.jsonl) · [Workbook mapping implementation](../../../backend/app/requirement_import.py)

## P1 — high-priority defects

| ID | Reproduction and actual behavior | Expected behavior and corrective action | Status and evidence |
| --- | --- | --- | --- |
| QA-P5-04 | Change imported quantity from 25 to 35. Persisted quantity becomes 35.0000, but provenance still says 25. | Keep the source row and append current value, editor source and revision history separately. The patch preserves earlier provenance without writing an accurate current-value history. | Open, confirmed. [API evidence](evidence/api-cases.jsonl) |
| QA-P5-06 | Submit two concurrent edits to the same objective. Both return HTTP 200 and one value overwrites the other. | Reject the stale write or present a resolution. Add an optimistic revision check to every draft mutation path. | Open, confirmed API race. Two-tab UI behavior was not exercised. [API evidence](evidence/api-cases.jsonl) |
| QA-P5-08 | Stop the disposable backend and submit using the real browser. The page shows “The request failed (500)” and Dismiss while preserving the composer. | Show a connectivity message and an explicit retry action or recovery instruction while retaining the text and file. | Open, cause confirmed at the browser proxy/client boundary. [Screenshot](evidence/backend-outage.png) · [Browser evidence](evidence/browser-supplemental.jsonl) |
| QA-P5-09 | Run the documented launcher twice in isolation. The second Vite invocation advertises an alternate port. | Check both services and reuse them, or exit with a clear collision message. Pin the configured frontend port and surface process-start failures. | Open. Alternate frontend port confirmed. A separate backend bind error was not captured. [Startup evidence](evidence/startup-cases.jsonl) |
| QA-P5-10B | Run the full packaging brief as the initial instruction in three live drafts. Two have an empty title despite correct supplied values. The explicit-title test succeeds. | Produce a proposed title or show it as a blocking omission when creating a complete RFx. Add a required-field check after a full creation turn. | Open, confirmed behavior. Prompt/tool completeness is the suspected cause. [Repeated live evidence](evidence/live-trials.json) |
| QA-P5-10C | Ask the live co-pilot to summarize the saved RFx. It returns a generic change failure. Ask for final completeness. It says structurally complete for issuance while the saved readiness state contains 23 pending assumptions. | Read-only requests should use the accepted snapshot and provide accurate readiness. Route summaries through a read-only path and provide the authoritative missing and pending checks to the review. | Open, behavior confirmed. Intent routing and absence of a shared authoritative review payload are suspected contributors. [Golden browser evidence](evidence/browser-cases.jsonl) |
| QA-P5-12 | Publish a valid test RFx and query both ORM records. Version 1 is superseded, version 2 is published, and version 2’s predecessor field is null. | Record the superseded version ID in the same transaction. Assert that accepted snapshot lineage can be followed without inferring relationships from version numbers. | Open, confirmed. The publisher does not set the predecessor field. [Snapshot evidence](evidence/extended-cases.jsonl) · [Publisher](../../../backend/app/rfx_copilot.py#L1426) |
| QA-P5-13 | Send relative quantity instructions on seeded lines. The two tested increments/decrements calculated correctly, but the tool only accepts absolute proposed values supplied by the model. | Let AI select the target and classify the operation. Perform validated decimal arithmetic against the accepted quantity in a revision-checked transaction. | Open, confirmed architectural behavior. No arithmetic mismatch was observed in these samples. [Targeted live evidence](evidence/targeted-cases.jsonl) · [Patch implementation](../../../backend/app/rfx_copilot.py#L434) |

The audited runs established no additional P2 or P3 product defect. Coverage limits are listed in the [test matrix](PHASE_5_TEST_CASES.csv).
