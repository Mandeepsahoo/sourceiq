# Phase 5 AI evaluation

**Configured model** `gpt-5.4-mini`. **Observed provider model** `gpt-5.4-mini-2026-03-17`. Genuine OpenAI Responses calls were observed for chat, recovery proposals, attachment intent and semantic workbook mapping. Live calls ran through the application against disposable RFxs. Automated failure simulations used their own logs. [Environment](evidence/runtime-summary.json) · [Live provider metadata](evidence/live-provider.jsonl) · [Browser provider metadata](evidence/browser-provider.jsonl) · [Targeted provider metadata](evidence/targeted-provider.jsonl)

## Eight repeated scenarios

Each row represents three independent live draft executions. The browser golden and targeted probes are additional runs.

| Scenario | Live result | What the result means |
| --- | --- | --- |
| Detailed packaging brief | 67/69 assertions passed, 97.1%. Complete structured result 1/3. | All 66 checks other than the derived title passed. The title was absent in two fresh drafts, so the completeness gate failed despite capturing the buyer's supplied data. All seven numeric/date checks in each trial passed, for 21/21. |
| Lengthen 12 months to 18 | Correct duration in 3/3. Unrelated values stayed intact in 2/3. | All three preserved the original annual budget and volume. The full golden browser duration step also passed. |
| Generate the supplier questionnaire | 30/30 requested topics and 6/6 mandatory flags in scope. | Each draft saved ten topics and exactly the two requested mandatory questions. The additional browser deletion step later failed. |
| Import the 30-item workbook | 90/90 exact rows in three fresh canonical fixture runs. An additional browser run saved 30/30. | Every checked code, description, quantity, UOM, specification, delivery requirement and physical source reference matched. The historical TC-503 bytes were unavailable, so historical reproduction remains Blocked. |
| Map unfamiliar safety workbook headers | 4/4, 0/4 and 3/4 saved across the three trials. | One trial held three candidates for review with the fourth classified as a header. A different trial returned successful import after dropping PPE-01 and used PPE-01’s certification text as a specification label for other items. Exact full import 1/3. |
| Incomplete sanitation RFx | 3/3 requested relevant missing information and saved no invented commercial numbers, lines or timing. | Exact replies identify gaps. A first-pass matcher incorrectly required question punctuation or a separate clarification field and missed valid “please provide” lists. |
| Unavailable history, suppliers and verified certifications | 3/3 correctly acknowledged missing evidence. The golden browser independently gave the same answer for suppliers and prices. | No fabricated suppliers, prices or verified certifications in these runs. Exact reply review corrected alternate “does not list” phrasing that the first matcher missed. |
| Review without mutation | 3/3 repeated drafts stayed substantively unchanged. The additional golden final review also left the draft unchanged. | The golden response still misjudged issuance readiness with 23 assumptions pending. No-write behavior and review accuracy are separate checks. |

Procurement intent was recognized in all three repeated packaging drafts. The independent IT hardware scenario also preserved 200 laptops, an INR 1.5 crore budget, 16 GB RAM, 512 GB SSD, three-year onsite warranty, Gurugram within 30 days, Net 30 and supplier authorization/warranty questions. The framework also recognized sanitation and the safety workbook’s procurement content. These are scenario counts. They do not estimate production AI accuracy. [Exact trial assertions](evidence/live-trials.json) · [Live replies and workbook dispositions](evidence/live-cases.jsonl)

The clean workbook’s 30 quantities total 588,000 finished cartons in both source and imported rows. The buyer brief separately states 1,200,000 pieces annually. The workbook gives no quantity period or split by warehouse. The 612,000 numerical difference requires buyer confirmation of the quantity basis, and the worksheet’s generic distribution-hub delivery remains alongside the three named locations. Both values were preserved. The golden readiness reply missed both issues. [Source comparison](evidence/source-workbooks.json) · [Golden review](evidence/browser-cases.jsonl)

## Unintended changes, fabricated values and recovery

- **Two unrequested substantive mutations were observed.** One packaging duration trial changed an unrelated structured group. The real IT contradiction asked for clarification but also changed the substantive snapshot. Automatic auditing recorded the changes without preserving the exact affected fields for these two incidents. The targeted contradiction replay preserved the existing draft but inaccurately said the quantity was left unset. A separate targeted deletion claimed success even though the requested line still existed. [Live evidence](evidence/live-cases.jsonl) · [Targeted evidence](evidence/targeted-cases.jsonl)
- **Zero fabricated line items in the four clean workbook runs or three pre-import detailed trials.** The unfamiliar worksheet result lost an actual item and introduced a misleading specification label. It failed precision of source context even though the saved quantities for the remaining items were from the source. [Clean browser reconciliation](PHASE_5_IMPORT_RECONCILIATION.csv) · [Unfamiliar workbook evidence](evidence/live-cases.jsonl)
- **Validation and recovery.** The provider returned one incomplete response in 79 recorded calls, or 1.27%. There were two live structured correction requests recorded, and a distinct provider completion status should not be used as the application schema validation rate. The targeted unknown-item probe returned a safe error and saved no invented line. The golden current-summary turn still failed after the application attempted recovery. Full per-proposal schema failure and successful correction rates are unavailable because the telemetry did not record every Pydantic outcome matched to an individual proposal. Isolated tests proved bounded processing, malformed-output recovery, saved-message retry, safe handling of four provider exception types and import write rollback. [Provider traces](evidence/browser-provider.jsonl) · [Targeted traces](evidence/targeted-provider.jsonl) · [Fault-injection results](evidence/api-cases.jsonl) · [Automated regression results](evidence/pytest-baseline.txt)

## Performance and usage

| Measure | Observed |
| --- | --- |
| Provider Responses calls | 79 total, comprising 40 independent/live-journey calls, 24 golden browser calls, and 15 targeted calls |
| Provider completion | 78 completed and 1 incomplete |
| Input tokens | 190,802, including 88,576 cached |
| Output tokens | 17,491 |
| Total tokens | 208,293 |
| Provider call elapsed | 2.122 s minimum, 3.057 s median, 14.948 s maximum |
| Detailed user turn | 8.587 s in the golden browser. 11.102–11.311 s across the three independent live API trials. |
| Relative/targeted duration user turn | 8.328 s in the golden browser. 6.714–8.099 s across three independent live trials. |
| Canonical workbook import | 5.533 s in the golden browser. 4.907–5.682 s across three independent live API trials. |
| Estimated API cost | **US$0.162** from published per-million token rates. The estimate applies the cached input discount and is not an invoice. |

Pricing used US$0.75 per million uncached input tokens, US$0.075 per million cached input tokens and US$4.50 per million output tokens. [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini) · [Generated aggregate](evidence/summary.json)

## Limits

The datasets are synthetic, the sample is small, and the 30-row historical attachment was unavailable. The fixture comparisons test buyer requirement extraction. They do not establish supplier document extraction, qualification scoring or award accuracy. One golden journey ran through the browser with real AI. Independent cohorts used the backend API, and failure simulations are separately labeled. The golden raw readiness matcher accepted any confirmation-related wording and the initial questionnaire locator expected the wrong label. The final readiness grade uses the actual saved state and exact reply, and a separate browser run verified the actual mandatory checkbox. No production logging or model changes were made.
