# SourceIQ PM Walkthrough

**Purpose:** Exercise the implemented sourcing workflow with a clean synthetic dataset without changing the preserved Golden RFQ or the previous test database.

## Clean walkthrough state

The active local app uses `backend/data/sourceiq-pm-walkthrough-20261203.db` and the empty `backend/data/supplier-objects-pm-walkthrough-20261203/` storage directory. It contains the generated synthetic baseline only:

- One unpublished draft RFx, `Annual Corrugated Carton Supply — FY2026`.
- 30 synthetic buyer line items, five fictional supplier records, 15 questionnaire questions, and synthetic historical spend.
- No response deadline, published version, supplier invitation, supplier response, extraction run, mapping/normalization/qualification decision, comparison snapshot, analyst conversation or award scenario.

The prior manual-test database (`backend/data/sourceiq-manual-test-20261203.db`), original database (`backend/data/sourceiq.db`), supplier objects, and Golden RFQ were left untouched. The PM walkthrough seed is not the Golden RFQ; it is the pre-response dataset used by the five synthetic supplier response fixtures. The application warns when requirements differ from the fixture source, while keeping simulation available for walkthroughs.

The app is available at [http://127.0.0.1:5176](http://127.0.0.1:5176); its backend health endpoint is [http://127.0.0.1:8002/api/health](http://127.0.0.1:8002/api/health).

## PM activity sequence

### 1. Review and publish the demo RFx

1. Open **Supplier responses** in the sidebar and select **Open seeded demo draft**.
2. In **Scope**, review the title, objective and delivery location. Set a future response deadline in India time, then choose **Save scope**. The seed is intentionally missing this mandatory field; use a date/time selected for the demonstration.
3. Review the 30 lines, 15 questionnaire questions, base currency and commercial terms. Do not change the seeded requirements if you plan to use the synthetic supplier fixtures.
4. Select **Review & publish**, inspect the publication snapshot, and choose **Confirm publication**. Publication is an explicit buyer decision.

### 2. Distribute and simulate supplier responses

1. Choose **Distribute RFx**.
2. In **Invitations**, select all five fictional suppliers and choose **Preview invitations**.
3. Review the supplier-facing requirement, questionnaire and commercial terms. Choose **Confirm simulated dispatch**.
4. After all five invitations are recorded, choose **Simulate all five responses**. The button stays available for non-seed RFxs. If a synthetic-data warning appears, the fixtures may not match the published RFx; treat them only as demonstration inputs, not actual supplier bids. No email is sent and no real suppliers respond.
5. Open **Supplier responses** and verify the five incoming messages. Open each response to review its original email/documents and audit history.

### 3. Extract and review supplier documents

1. Open a response and find **Document intelligence**.
2. Choose **Process response** to process supported documents, or process a specific document. Inspect extraction activity, raw values, field evidence and review-required issues.
3. If a run fails transiently, use **Retry extraction**; use **Reprocess document** for a revised source. Keep the original document and earlier run available.
4. Treat every extracted value as a proposal. Check the source reference before accepting downstream mapping or qualification decisions.

**Live-provider dependency:** extraction uses the configured server-side OpenAI Responses API. The latest 8002 logs showed `RateLimitError`; no live extraction should be expected until the OpenAI project has available quota and the rate limit clears. The saved source and failed run remain available for retry.

### 4. Match, correct and normalize quotations

1. In **SKU mapping review**, generate deterministic suggestions; use **Ask AI for semantic candidates** only if the configured provider is available. A model suggestion is not a buyer decision.
2. Compare supplier item codes, descriptions, specifications and source evidence against each buyer SKU. Confirm or reject each mapping with a reason. Do not silently map ambiguous or conflicting lines.
3. Where required, append a correction to quoted price, currency or pricing basis with a reason; retain the raw supplier value.
4. Choose the normalization action only after mapping, price/currency/basis evidence and an explicit conversion basis are reviewed. For FX, use an approved rate and as-of date. Do not infer missing weight, unit conversion or price.
5. Review commercial terms and choose **Accept applicability**, **Defer**, or **Reject** with scope, applicability and reason as required. Only supported, source-matched line percentage discounts, MOQ constraints and exact per-unit line freight affect current calculations; taxes, fixed/location freight, conditional/group discounts and other unsupported terms remain excluded or blocking.
6. Review **Qualification** answers and evidence. Record buyer decisions for each answer; missing proof remains pending and does not pass a mandatory requirement.
7. Review **Delivery coverage** for each RFx location. Confirm coverage only when the source evidence supports that site.

### 5. Compare bids

1. Choose **Compare bids** in the **Sourcing workflow** sidebar.
2. Select the published demo RFx and choose **Open comparison**.
3. Choose **Build comparison**. Review response status, line coverage, source amounts, normalized rates, blockers, exclusions and evidence lineage. Unknown/missing prices must remain blank, never zero.
4. Refresh the snapshot after any accepted mapping, correction, qualification, coverage or commercial-term decision. Export the snapshot CSV only after checking the pinned version and blockers.

### 6. Ask the procurement analyst

1. Choose **Analyst** in the sidebar and select the same published RFx.
2. Build the comparison snapshot if one is not already selected.
3. Ask a question about an exact supplier code, SKU or the comparison. Check the deterministic evidence/lineage shown under the answer.
4. If OpenAI returns a provider error, the question is saved for retry. Do not treat a failed or ungrounded response as analysis.

### 7. Build and review award scenarios

1. Choose **Award scenarios** and select the same published RFx.
2. Build a comparison snapshot first if needed.
3. Select a supported strategy and choose **Build proposal**.
4. Review eligible allocations, site quantities, excluded suppliers/locations and every blocker. An incomplete proposal cannot be approved.
5. If the scenario is complete, enter a reason and choose **Approve proposal**. This records buyer approval only; it does not send an award or contact a supplier.
6. Export the proposal CSV and verify its pinned comparison snapshot and calculation version.

## Expected outcomes and current limits

- Before publication, **Distribution** and supplier simulation are unavailable.
- Before simulated or manually recorded supplier responses, comparison shows supplier `no_response` status, analyst tools have no bid evidence, and award proposals remain partial with blockers. This is expected, not a zero-price comparison.
- The analyst requires real OpenAI availability. The latest live provider condition is rate limiting/quota; it was not bypassed or mocked in the running app.
- Taxes, fixed and location freight, freight-inclusive supplier selection, broad discount allocation, advanced capacity optimization, authentication and tenant isolation remain incomplete. An award proposal is advisory and requires buyer review.
- Browser visual UAT was not completed because the Windows Computer Use runtime failed initialization. Production build and API checks are not a substitute for visual acceptance.
