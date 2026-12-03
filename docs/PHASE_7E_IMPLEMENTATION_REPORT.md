# Phase 7E — Supplier response context and role controls

**Status:** Contextual extraction and role controls are implemented; cross-source applicability still requires buyer review.

## Implementation

- Published RFx context supplies event/version, requested item identifiers/descriptions, issued questionnaire codes/questions and source role. Independent ground truth is not loaded by runtime extraction.
- Attachment role flows from Phase 6 intake through the extraction handoff and is returned by the response activity API and displayed in the UI.
- Only `questionnaire` and `email_body` source roles may create questionnaire-answer observations. Proposals from quotation, certificate, technical-support or unclassified sources are withheld from the answer section with a reclassify/reprocess issue. Original source and raw provider attempts remain available.
- Group prices, historical references and supplier amendments have distinct typed observations. Cross-document differences remain review-required; no extraction order selects a current value.
- Itemized email price candidates missed by the initial structured output receive at most four focused recovery calls with four candidate rows each. Recovery requires source-backed identity and price on the same cited row. A completed recovery clears a specific stale “other listed prices not expanded” issue; unrelated missing-scope issues remain.

## Verification

- Role allowlisting, buyer-question code whitelisting, cross-document differences and bounded same-row email recovery are covered in the final backend suite (**134 passed total**).
- One real OpenAI targeted run against the unchanged Cedar email persisted 4 source runs and extracted 15/15 explicit line codes, raw prices, INR currencies and per-kg units; the dedicated questionnaire also matched 15/15 exact answers. Its evidence report contained 140 checked and 17 invalid citations, so those invalid fields remain review-required.
- A previous five-supplier real-model pass extracted 75/75 dedicated questionnaire answers with exact text. It also proposed questionnaire observations from other source roles; the final deterministic role guard prevents those proposals from being accepted. The final full five-supplier rerun was rate-limited, so the updated guard has automated verification but not a successful post-change full live replay.

## Limits

Historical references stay unresolved without their cited source. Amendment precedence is not inferred. Candidate answer mapping is not a qualification decision, and documentary claims do not authenticate certificates.
