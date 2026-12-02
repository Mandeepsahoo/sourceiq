# SourceIQ Phase 6 implementation report

Phase 6 extends the buyer RFx workflow through simulated distribution and original supplier-response intake. The existing React/Vite, FastAPI, SQLModel and SQLite stack remains in place.

## Delivered workflow

| Capability | Implementation |
| --- | --- |
| Publication and amendments | Review the saved RFx and explicitly confirm publication. The issued version freezes the title, objective, scope, delivery and response deadline, currency, commercial terms, lines, technical specifications, questionnaire and qualification requirements. A revision records its reason and predecessor, starts a separate editable draft and keeps earlier issued packages and replies accessible. |
| Supplier invitations | Select active vendors and preview personalized messages; confirm simulated dispatch. The simulation records one invitation and outbox message per issued version/supplier. Download the issued requirement sheet, supplier questionnaire and commercial terms from the outbox. The provider makes no external email calls. |
| Raw supplier replies | Receive the five original synthetic Excel, PDF, Word, image and email responses against the compatible demo version. Preserve questionnaire, capability and certificate originals. Manual intake supports email-only replies, multiple original documents and EML messages with attachments. |
| Response management | Track awaiting replies, acknowledgement, decline, receipt, unmatched records, late or earlier-version replies, repeated documents and quotation revisions. Associate an unmatched reply explicitly. Record-based counts come from the selected version. |
| Evidence and handoff | Every stored file has scoped message and document IDs, filename, media type, size and SHA-256. The backend verifies content on download. An associated response has an `awaiting_extraction` state and a typed payload for Phase 7. Quotation validation and supplier qualification remain pending. |

## Engineering verification

| Check | Actual result |
| --- | --- |
| Backend regression | **84 tests passed in 37.20 seconds**, with the existing Starlette/httpx TestClient deprecation warning. The six Phase 6 integration tests include five-supplier dispatch, original-format intake, duplicate handling, email and MIME preservation, earlier and late quotations, safe failure/retry, handoff and restart. The receipt test compared 20 original documents byte-for-byte. |
| Frontend | TypeScript and the Vite production build passed. The generated assets contained neither the configured provider credential nor the direct provider hostname. The working frontend on port 5174 returned a healthy API response and five supplier master records. |
| Browser journey | **15 checks passed** on disposable services. The run exercised explicit publication, five invitation previews and dispatches, five raw replies, duplicate replay, original-byte integrity after an actual restart, unsupported-file feedback, a late email-only response, association, and earlier-version preservation. The deadline setup used the existing draft API. The browser driver canceled native save capture, so the browser fetched the visible download link and verified its HTTP attachment headers and SHA-256 before and after restart. |

[Backend output](docs/qa/phase-6/backend-results.txt) · [Frontend build](docs/qa/phase-6/frontend-build.txt) · [Browser acceptance replay](docs/qa/phase-6/browser-results.txt)

## Manual verification

1. Open SourceIQ on port 5174 and choose **Supplier responses → Open seeded demo RFx**. In **Scope**, enter a future response deadline in India time and save. A draft without a deadline cannot publish. Select **Review & publish**, check the snapshot and select **Confirm publication**.
2. Select **Distribute RFx**. Choose the five suppliers and preview the invitations. Select **Confirm simulated dispatch** and check the **Outbox**. Open an invitation and download the requirement sheet, questionnaire and terms.
3. In **Invitations**, select **Simulate all five responses**. Confirm five incoming messages and open several originals from the response table. Repeat the simulator and confirm the count stays at five. Check for the Excel, PDF, Word, rate-card image and EML originals.
4. Select **Record response** and enter an original email subject and body. Leave the supplier unmatched to exercise explicit association. To record a replacement offer from a supplier who already replied, select its latest quotation as the predecessor. Both revisions remain readable.
5. Open **Published RFx** and create a revision with a reason. Edit and publish the new draft. Select the earlier version and confirm its requirements and replies remain intact. A material change blocks reuse of fixed demo quotes. Manual intake remains available.

## Known limitations and data boundaries

- The supplier originals match the pre-existing seeded annual demo. During the read-only verification, the working Golden RFQ was already published as v2 with its earlier deadline and zero mailbox messages. Its 30 line items and 10 questions matched the Phase 5 checkpoint. Phase 6 QA made no changes to this RFQ or its budget treatment.
- Uploads support XLSX, PDF, DOCX, JPG, PNG, TXT and EML. The limits are 10 files, 10 MB per file and 30 MB total, including extracted MIME attachments. Original document access uses downloads and plain-text mail display.
- Native browser file-save capture remains unverified in the automated browser. The served bytes, attachment headers and persisted originals were verified separately.
- Intake is synchronous. Failed requests show the failure and retain the browser form for retry. A filesystem object written before a failed database commit may remain unreferenced. Content-addressed objects can be reused on retry and need no special restoration beyond storage backup.
- The prototype uses one local workspace. There is no tenant authentication. Original files, the supplier object directory and SQLite must all be preserved for a full backup. The fixture certificates are marked invalid demonstration material.

## Phase 7 readiness

The typed handoff is available at `GET /api/distribution/events/{event_id}/responses/{response_id}/handoff`. It includes the response ID, event and issued version, supplier ID, original email body, document IDs, storage keys and hashes, processing state, and quotation revision lineage. Phase 7 can consume this contract to perform actual document extraction after separate approval. Extraction, normalization, qualification decisions and award analysis are outside the delivered Phase 6 scope.
