# SourceIQ Live Demo and Analyst Conversation Script

**Audience:** Aerchain assignment reviewers  
**Format:** Live application walkthrough with a recorded analyst conversation  
**Target duration:** 7–9 minutes, excluding processing waits  
**Status:** Script prepared; no recording has been made. The operator must complete the preflight below before recording.

## Source brief and demo boundaries

The assignment asks for a working prototype and a recorded walkthrough of an analyst conversation, with the presenter choosing useful questions. It emphasizes an end-to-end sourcing journey, real AI loops, varied supplier response files, evidence-backed comparison and defensible award decisions. This script uses the currently implemented local workflow and identifies the places where the prototype is incomplete. It does not treat planned features as delivered.

Use the isolated PM walkthrough seed described in [PM_WALKTHROUGH.md](PM_WALKTHROUGH.md), not the preserved Golden RFQ or the user's working database. The active app is expected at `http://127.0.0.1:5176`; API health is at `http://127.0.0.1:8002/api/health`. The baseline has one unpublished synthetic RFx, 30 synthetic buyer lines, five fictional suppliers and 15 questionnaire questions. It has no deadline, invitations, responses, extraction records, comparison, analyst history or award scenario.

Supplier invitations and responses in this walkthrough are simulated fixture records. They do not send email and are not actual supplier submissions. Document extraction, semantic mapping assistance and analyst reasoning use the server-side OpenAI Responses API. The most recently observed provider condition was rate limiting/quota; a successful live model answer has not been verified for this walkthrough. Do not invent or read out an answer if the provider fails.

## Preflight: do this before inviting reviewers

1. Open the app at `http://127.0.0.1:5176` and check that the page loads. Open `http://127.0.0.1:8002/api/health` and confirm the API and database report healthy.
2. Confirm the backend points at the isolated `sourceiq-pm-walkthrough-20261203.db` and its matching empty supplier-object directory. Do not run reset, reseed, or cleanup operations against the Golden RFQ or the original database.
3. Confirm server-side OpenAI credentials and project quota are available. Make one live analyst request in the workflow before the recorded session. If it returns rate-limit, authentication, timeout, or provider errors, stop: restore provider access and retry before recording the analyst segment. Never substitute a canned answer.
4. Confirm the five demo response fixtures are available and compatible with the untouched seeded RFx. Keep the fixture compatibility guard enabled.
5. Choose a future response deadline suitable for the demo. Do not claim the seed is publication-ready until the missing deadline is supplied and the UI's publication validation passes.
6. Keep the exact supplier, SKU, amount, currency and evidence references shown by the app visible. Questions below use bracketed placeholders that the presenter fills from the live screen.

**Do not start the recording** if preflight fails. The fallback is to show the explicit error/retry state and disclose that the live analyst segment could not be completed; it is not to narrate hypothetical results as if they were returned by the application.

## Run of show

### 0:00–0:40 — Set the trust context

**Application action**

- Open the SourceIQ app and show the seeded demo RFx selected from **Supplier responses** using **Open seeded demo draft**.
- Keep the app URL and the draft/version state visible.

**Narration**

> “This is SourceIQ, a sourcing workspace that carries a buyer requirement from RFx drafting through supplier response review, comparison and an advisory award scenario. I’m using an isolated synthetic demo dataset. Supplier invitations and responses in this run are simulated records, not emails or real vendor submissions. Where AI interprets documents or questions, the application calls the configured server-side model; the values and evidence still need buyer review.”

### 0:40–1:35 — Make the RFx publishable

**Application action**

1. Open **Scope** and briefly show the title, objective, delivery location and deadline field.
2. Enter a future response deadline in India time and save the scope. Use a date agreed for the actual presentation; do not reuse an expired fixture date.
3. Show the existing 30 lines, questionnaire and terms without editing them.
4. Select **Review & publish**, inspect the validation and snapshot, then choose **Confirm publication** only if all required checks pass.

**Narration**

> “The RFx is an explicit buyer-owned record. Before publishing, I check that the requested scope and commercial terms are present and that suppliers have a valid response deadline. The demo seed intentionally lacks that deadline, so I supply it here. Publishing creates a versioned buyer decision; it does not invite suppliers by itself.”

**Presenter note:** If publication validation reports another missing requirement, do not bypass it or silently edit unrelated fixture requirements. Resolve only with a clearly identified buyer-approved value, or stop and record the blocker.

### 1:35–2:20 — Distribute to the five demo suppliers

**Application action**

1. Open **Distribute RFx**.
2. Select the five fictional suppliers; inspect **Preview invitations**.
3. Confirm **simulated dispatch** and then select **Simulate all five responses**.
4. Open **Supplier responses** and show the incoming response records and source files.

**Narration**

> “Distribution is represented here as a simulation. I can inspect the supplier-facing RFx before confirming the fixture dispatch. The next action creates five synthetic responses from the demo source set. No external message is sent, and these are not real supplier commitments. The original source files remain available alongside processing history.”

### 2:20–3:25 — Process and inspect source evidence

**Application action**

1. Open one response and its **Document intelligence** workspace.
2. Choose **Process response** and wait for the live extraction run to finish.
3. Show a detected quote line and open its evidence reference. Point out the file, source location and raw value.
4. Show a review-required or missing field if one is actually present. Do not accept a value simply because the model returned it.
5. Repeat or summarize processing status for the other responses. Process each supplier as time allows.

**Narration**

> “The model proposes structured values from the supplier’s own document. I can trace a candidate back to its source evidence, inspect the raw wording, and see where information is missing or needs review. An extraction is not a buyer decision. If the provider fails, the source and failed run remain visible for retry; I will not replace the result with a guessed value.”

**Presenter note:** A complete five-supplier replay and extraction accuracy are not verified for this walkthrough. State the actual completion count and any failures shown on screen.

### 3:25–4:30 — Review SKU mapping, commercials and qualification

**Application action**

1. Open **SKU mapping review**. Generate suggestions and compare a visible supplier item to the corresponding buyer SKU. Confirm only a supported, unambiguous match; reject or leave uncertain mappings pending.
2. Show a raw quote value beside any accepted normalized rate. If currency or UOM conversion is needed, inspect the explicit rate/basis and as-of date before accepting.
3. Open **Commercial terms** and show one accepted, deferred, rejected or blocking term as actually recorded.
4. Open **Qualification** and show evidence and buyer decision state for a requirement.
5. Show **Delivery coverage** and its evidence-backed status for a destination.

**Narration**

> “This review step separates supplier claims from buyer decisions. I do not silently map an ambiguous SKU, convert an unknown unit, or treat a missing price as zero. Raw quoted values are retained. The current prototype applies only the supported normalization and term rules shown here; taxes, fixed or location-specific freight, broad discount allocation and advanced capacity optimization remain limitations.”

### 4:30–5:15 — Build the comparison snapshot

**Application action**

1. Open **Compare bids**, select the published RFx and choose **Open comparison**.
2. Choose **Build comparison** after the relevant reviews are complete.
3. Point to supplier response status, line coverage, raw amounts, normalized values, blockers and exclusions. Show that missing offers remain unknown/blank.
4. If you change a reviewed mapping, term, qualification or coverage decision, rebuild the snapshot and confirm the new snapshot is selected.

**Narration**

> “The comparison is a snapshot of the reviewed sourcing data. It keeps quote evidence and the applied normalization basis connected, and it exposes gaps instead of converting them into zero-cost offers. I refresh the snapshot after a material buyer decision so the analyst and any scenario use the same current comparison.”

### 5:15–7:20 — Record the analyst conversation

**Application action**

1. Open **Analyst**, select the same published RFx and the current comparison snapshot.
2. Read the exact vendor codes, SKU codes and blockers from the live screen. Substitute them into the bracketed prompts below; do not use a made-up code.
3. Ask the questions one at a time. Wait for each real response, then show the selected evidence/tool result or lineage panel.
4. Ask the follow-up only if the first answer exposes that blocker.

**Opening narration**

> “I’m going to ask the analyst questions a sourcing manager needs before deciding what is comparable and what still needs attention. The analyst is grounded in this selected comparison snapshot. I’ll check each response against its source and calculation lineage.”

**Question 1 — overall comparability**

> “Summarize supplier response status, qualification status, line coverage, complete estimated amounts and unresolved blockers for this RFx. Which totals are genuinely comparable, and what remains unknown?”

**Narration after the live answer**

> “I’m checking that the answer distinguishes response and qualification status, and that it calls out incomplete coverage or terms before comparing totals. The answer should be supported by the selected snapshot, not by an unsupported assumption.”

**Question 2 — a specific line**

Choose a real SKU code visible in the comparison table and ask:

> “For SKU [paste visible SKU code], compare each supplier’s raw quoted amount and normalized unit rate. Explain the evidence-backed blockers and excluded terms. Do not treat missing offers as zero.”

**Narration after the live answer**

> “For this line I can distinguish the supplier’s original quote from the normalized comparison value and inspect why any offer is blocked or excluded. I’ll verify those references in the line comparison before relying on them.”

**Question 3 — a specific supplier**

Choose a real supplier code shown in the response/comparison view and ask:

> “For supplier [paste visible supplier code], summarize response coverage, qualification, award-eligible lines and the blockers preventing full eligibility.”

**Follow-up — only when the response identifies an actual blocker**

Replace `[blocker]` with the exact blocker returned by the analyst:

> “Which specific source evidence or buyer decision would resolve [paste actual blocker], and what would remain unverified afterward?”

**Closing narration for the conversation**

> “The analyst helps me navigate reviewed evidence; it does not make the award decision. I can trace the answer to the comparison and its source records. Where evidence is absent or a term is outside the implemented calculation rules, the responsible answer is to disclose the limitation.”

**Recording stop conditions:** If an answer errors, is not grounded in the selected snapshot, invents a value, or cannot be traced to displayed evidence, stop the analyst recording. Preserve the error for engineering review; do not repeat the question until an answer appears and then omit failed attempts from the evaluation record.

### 7:20–8:10 — Review an advisory award scenario

**Application action**

1. Open **Award scenarios** for the same RFx and comparison snapshot.
2. Select **lowest eligible per line** (or the strategy actually available), then **Build proposal**.
3. Review the proposed allocations, exclusions, eligibility blockers and any uncovered lines.
4. If partial or blocked, leave it unapproved and show why. If complete, approval requires an explicit rationale; approval records a buyer decision and does not send an award.

**Narration**

> “The scenario is an advisory proposal based on eligible, reviewed offers. I inspect the excluded suppliers and uncovered lines before considering approval. If it is partial, I leave it unapproved. Even a complete approval records the buyer’s decision only; this prototype does not send a supplier award.”

### 8:10–8:40 — Close with scope and limitations

**Narration**

> “This walkthrough demonstrates the implemented path from a buyer RFx through simulated responses, evidence review, comparison, grounded analyst questions and an advisory award proposal. The supplier activity is synthetic. Remaining limitations include live-provider availability, completion of a full five-supplier extraction replay, supported commercial normalization boundaries, advanced optimization, and authentication and tenant isolation. Those limitations are visible and should be closed before presenting this as a production-ready procurement system.”

## Recording checklist

- [ ] Correct isolated database and supplier-object directory confirmed.
- [ ] Health endpoint and app load successfully.
- [ ] Deadline supplied and publication validation passes.
- [ ] Simulated dispatch explicitly disclosed; no email implied.
- [ ] Actual response count and extraction outcomes stated accurately.
- [ ] At least one field-level evidence reference inspected.
- [ ] Comparison snapshot refreshed after material review decisions.
- [ ] Analyst questions use live supplier/SKU codes and real returned answers.
- [ ] Analyst lineage inspected; no answer is improvised or paraphrased beyond evidence.
- [ ] Partial award remains unapproved; any approval is described as a recorded buyer decision only.
- [ ] Recording file saved and separately reviewed before submission.

## PM presenter notes

- If an action produces an error, say what the application showed and pause. Do not turn an error into an imagined successful flow.
- Distinguish “not quoted,” “not extracted,” “not reviewed,” “ineligible,” and numeric zero.
- Use “synthetic fixture response” every time demo supplier activity is described to an external reviewer.
- Avoid claiming charts, a complete all-format five-supplier evaluation, automatic award execution, or production readiness. The current analyst surface is conversational/text and evidence-oriented; an assignment request is not proof that every requested surface has shipped.
- The assignment also asks for a separate one-page note on decisions and deliberately excluded scope. This script does not replace that note or the actual recording.

## Related operator runbook

For clickable UI sequence and state details, see [PM_WALKTHROUGH.md](PM_WALKTHROUGH.md). For current release evidence and outstanding readiness work, see [PHASE_15_SUBMISSION_READINESS.md](PHASE_15_SUBMISSION_READINESS.md).
