# Phase 6 implementation plan — RFx distribution and supplier response management

**Status:** Proposed. Product Manager UAT approved Phase 5 functional progression. Phase 6 application changes require explicit approval of this plan. The scope follows the Phase 6 product brief and requirement F02 of the Aerchain assignment. Earlier roadmap numbers are retained as historical milestones. [Assignment](ASSIGNMENT.md) · [Current roadmap](BUILD_PLAN.md) · [Phase 5 checkpoint](qa/phase-5/PHASE_5_CHECKPOINT.md)

## Objective and boundaries

Let a buyer distribute one approved RFx version to five fictional suppliers, then collect their original responses and documents in a version-aware inbox. Suppliers can respond in their own formats. Show simulated email activity as such. The endpoint of this phase is a verified, evidence-preserving submission that a later extraction service can consume.

Support Excel, PDF, Word, a photographed rate card in JPG or PNG, plain text or EML, and supporting certificates or questionnaire files. Preserve both email body and attachments, including email-only offers. Real outbound mail, AI extraction of supplier prices, normalization, qualification decisions, and award recommendations belong to later approved increments.

## Scope and delivery sequence

| Slice | Product behavior | Exit gate |
| --- | --- | --- |
| 1. Publication and version contract | Reuse the Phase 5 readiness and explicit confirmation flow. Verify immutable published scope, title, line IDs and requirements, deadlines, provenance and questionnaire flags. Invitations bind to the selected published version. Issue a revision as a separate version with its original and reason readable. | Incomplete drafts cannot publish or dispatch. A revised RFx leaves earlier issued versions and their documents stable. |
| 2. Supplier selection, package and outbox | Select active suppliers from the existing vendor master. Generate a preview and download package from one published version. Explicit approval creates a simulated email and delivery audit record per supplier. | Five suppliers receive five simulated outbox entries with correct recipients, published version and unchanged package digests. Repeated submission leaves one delivery record per intended invitation. |
| 3. Raw intake and inbox | Simulate one or five compatible fixture responses, accept manual uploads and email-only offers, and link messages to the correct RFx and supplier. Keep unresolved associations in an inbox queue. | The five original heterogeneous responses and supporting documents enter the inbox and remain downloadable byte-for-byte after restart. No extracted, normalized, qualified or award data are inserted. |
| 4. Status, revisions and handoff | Track acknowledgements, declines, awaiting and received separately from processing and qualification. Show lateness, duplicate disposition, revisions and older response versions. Define a typed handoff for subsequent extraction. | Retrying or re-running the simulator does not duplicate responses. Valid revisions preserve earlier evidence. Inbox and tracker totals reconcile to records. |

## Reuse and data changes

- Reuse the React/Vite shell, routing and table conventions, API client, co-pilot review/publication UI and SQLite session setup. Keep the working frontend on 5174.
- Reuse SourcingEvent, RFxVersion, RFxLine, QuestionnaireQuestion, Vendor, Invitation, Submission and Attachment. Use the existing published predecessor relationship. Confirm that every distributed field has a version-owned snapshot value. Phase 5 keeps title and objective on SourcingEvent, so freeze those fields as part of the published contract before enabling revisions or distribution.
- Extend Invitation with lifecycle timestamps and a durable reference to the simulated recipient and outgoing package. Keep one logical invitation per published version and supplier. Record subsequent explicit resend attempts as audit events.
- Add a lightweight mailbox/message record with direction, transport, external or simulated message identity, thread/in-reply-to reference, received/sent timestamps, sender, recipients, subject, body, and optional RFx-version and supplier association. Use a separate unresolved state so a raw inbound message need not pretend to be a known vendor submission.
- Reuse Submission revision fields and the existing per-version/vendor revision uniqueness constraint. Associate accepted submissions with the raw inbound message and the selected exact version. Record transport and lateness without marking a supplier qualified.
- Extend Attachment metadata with the required safe storage key, original display filename, detected format, size, hash, role and receive time where fields are not already present. Keep raw mail and documents under ignored local storage with app-generated keys. Reuse existing source fixtures by reading and preserving their original bytes. Preserve metadata and submitted originals across retry and restart.
- Use an audit record for selection, dispatch, receipt, association, duplicate disposition, and revision decisions. Use additive SQLite migrations and verify backup/restore before exercising them against the working database.

| State axis | Proposed values and rule |
| --- | --- |
| RFx lifecycle | Draft, published, superseded. Publishing is an explicit buyer act. Distribution cannot update published requirements. |
| Invitation/participation | Queued for simulation, simulated dispatch, awaiting reply, acknowledged, declined, received. Derive displayed counts from actual records. |
| Intake/association | Unmatched, associated, duplicate or rejected. Lateness is a separate flag against the targeted version's UTC deadline. |
| Intake processing | Processing, completed, needs review, or failed with a reason. Retry recoverable receive/storage failures against the original message identity. Completed means the raw submission and its attachments are persisted. |
| Extraction processing | Awaiting extraction after a completed intake. A later approved extraction increment owns transitions out of this state. |
| Quotation validation and supplier qualification | Pending or unavailable until an approved later flow supplies validated evidence and a review decision. |

## Proposed API and screens

Keep typed request/response objects and version-level access checks. Use server-side generated identifiers and canonical references rather than trusting client-supplied storage paths. Routes below are proposed contracts.

| Area | Proposed API | Frontend |
| --- | --- | --- |
| Issue and inspect an RFx | Existing publication endpoint plus GET published version/details and revision list. A separate command starts an editable revision. | Publication review, published snapshot and version selector |
| Suppliers and invitations | GET active vendors, preview invitations for a published version, POST confirmed simulated dispatch with idempotency, GET tracker/outbox. | Multi-select suppliers, invitation preview, package download, simulated outbox and tracker |
| Receive and associate | POST multipart/manual response, POST simulation for selected vendors or all compatible fixtures, GET inbox and response details, PATCH explicit unmatched association, POST retry for a recoverable intake failure. | Inbox filters, create/upload form, response detail, association and retry actions |
| Preserve documents | GET permitted originals by attachment ID, with safe download disposition, size and media metadata. | Original-file access, safe preview where supported and downloads |
| Handoff | Typed internal read contract with response ID, RFx ID, version, supplier ID, original email body, document IDs, safe storage keys/hashes, processing state and revision. | Received/awaiting extraction display and revision history |

## Processing and architecture decisions

1. Build invitation packages from version records on the server. Include the requirement sheet, commercial terms, questionnaire, deadline and declared quotation currency. Record the exact artifacts and hashes sent with each dispatch. Label fixture and transport activity as simulated in the UI and logs.
2. Keep the simulator behind an email transport interface. Do not send to external addresses. Use deterministic fixture identifiers and verify SKU set, version basis, questionnaire revision where relevant, and delivery scope before assigning a fixed fixture to an event. Present an actionable mismatch and use the matching demo event or a manual response when the published version differs materially.
3. Preserve originals before exposing a successful intake. Validate size/count and supported formats server-side, use ignored storage with generated relative paths and checksums, and tie successful metadata and originals to a recoverable receive operation. Confirm attachment and aggregate limits before Phase 6 implementation. Treat email body and document content as untrusted text/data.
4. Use database-side uniqueness for duplicate message identity and simulation retries, scoped to the correct transport/account and version as appropriate. Preserve legitimate revised quotation messages. A repeated file may share storage evidence but must not erase its independent message history. Use an explicit supersedes relationship for a new submission revision.
5. Determine lateness from the specified version's recorded response deadline and server-side UTC receipt time. A valid late or older-version reply remains visible with its original association and reason. Manual reassociation preserves the first receipt and leaves an audit trail.
6. Keep Phase 5 buyer workbook import separate from supplier intake. The former edits buyer requirements only after an authorized import. The latter preserves raw supplier material for later real extraction.

## Dependencies and open decisions

- Approve this plan before implementing any endpoint or schema change.
- Reconcile and authorize changes to the preserved Golden RFQ before using it for supplier dispatch. Its existing 30 source lines are verified, but its saved duration, payment, delivery scope, two mandatory questions and deadline differ from the approved demo brief. The INR 4 crore value is recorded as an annual budget without clear RFQ-specific scope. Confirm its treatment and the final four criteria before issue. The broader demand of 1.2 million pieces and the approved RFQ estimate of 588,000 cartons annually remain distinct.
- Verify fixture compatibility against the eventual issued version. Original fixture buyer requirements and supporting docs predate the approved three-site allocation and the updated commercial terms.
- Confirm the simulated contact policy, fixture compatibility rule, maximum upload/mail sizes, and whether generic safe previews are sufficient for the first delivery increment. Manual upload remains available when a fixture cannot be attributed safely.
- The current local prototype has no production identity or tenant access control. Plan deployment separately from local UAT, and scope every record route to its owner event/version even in the local implementation.
- Keep the historical TC-503 worksheet-reproduction gap recorded as an evidence caveat. The product owner approved Phase 5 functional progression and the canonical substitute was replayed independently. This does not establish the historical upload's exact bytes.

## Edge cases and test strategy

| Check | Evidence to produce |
| --- | --- |
| Invalid, incomplete or changed RFx | Unit/integration tests for publication gates, stale draft revisions, immutable issued contents, version binding and exact package contents. Browser exercises preview, confirmation and blocked dispatch. |
| Duplicate or concurrent dispatch | One logical invitation and recorded attempt history for five approved suppliers. Provider failure and retry cannot create accidental extra deliveries. |
| Raw heterogeneous replies | Integration checks for all five original formats, multi-file and email-only responses, exact file hashes, and access after restart. Browser checks original-file access and no mandated template. |
| Unsupported, empty, oversized or interrupted upload | Actionable error and consistent processing state. Preserve a previously saved message and avoid orphaned authoritative submissions. |
| Unmatched, declined, late and older-version reply | Correct inbox/status, optional manual association with audit history, and immutable original text and timestamps. |
| Revisions and duplicates | Idempotent repeated simulator and mailbox processing. A deliberate revision creates an independent versioned row with predecessor and original evidence. |
| UI metrics and handoff | Compare dashboard/tracker counts to database records. Every accepted response has matching RFx/version/vendor, raw message, attachment IDs and pending processing state. |
| Regression and environment | Existing backend suite, frontend type checks/build, Phase 5 golden smoke and browser replay of Phase 6 from published snapshot to raw inbox. Verify port 5174. |

Approval applies to the proposed work above. Supplier pricing extraction, normalization and awards remain outside this increment.
