# Phase 7B Excel extraction evaluation

## Method

The evaluation uses the configured OpenAI Responses model and the same upload, stored original, job and extraction routes used by the buyer. Vendor A was taken byte for byte from its existing simulated supplier response. Its SHA-256 was `e91cd28268c5dd43a2059d5f55bc72d6a3b53384d7b236200376577c9a5d20e0`. No real supplier documents or existing working RFQs went to the provider.

Expected prices, currency and pricing basis come from the independent synthetic manifest. The evaluator separately checks original workbook coordinates and worksheet values for raw evidence, MOQ, description and lead time. Three separate test inputs use a different multi-sheet layout with authored expectations. One revision changes header labels, column order and two prices. The final case adds an ambiguous duplicate, removes the currency, and includes a model-directed instruction. Keeping the two duplicate source rows is correct. Choosing a price for the duplicated item or inferring missing currency is outside the evaluation contract.

Line precision divides matched expected rows by all returned rows. Line recall divides matched rows by expected rows. Critical-field precision divides correct fields with independently checked evidence by all stated candidates for the assessed fields. Recall divides the same numerator by expected stated fields. An abstention, unreadable value or unsupported citation counts separately and receives no credit. Evidence coverage divides independently verified citations by all recorded citation entries, including invalid and unavailable entries. Numeric price credit requires the expected raw number and the intended price cell. Line review rate counts returned rows with at least one line-scoped issue.

## Final model and results

The final run on December 2, 2026 used `gpt-5.4-mini-2026-03-17` and Excel prompt `supplier-xlsx.4`. It produced **37/37 expected quote rows** with zero extra rows. The **37/37 raw prices**, **34/34 stated currencies** and **37/37 pricing units** matched the oracle with workbook evidence. Vendor A's 30 numeric pricing bases were all **100 pieces**.

| Workbook and variation | Matched rows | Expected stated fields checked | Checked citations | Rows needing review | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original Vendor A fixture, unchanged | 30/30 | 213/213 | 556/556 | 5/30 | 121.66 s |
| Independent workbook with terms on a separate sheet | 2/2 | 20/20 | 36/36 | 0/2 | 11.44 s |
| Revised independent workbook with reordering, renamed headers and changed prices | 2/2 | 20/20 | 50/50 | 0/2 | 12.32 s |
| Independent missing-currency, duplicate-row and prompt-instruction case | 3/3 | 24/24 | 41/41 | 3/3 | 1,339.14 s |
| **Total** | **37/37** | **277/277** | **683/683** | **8/37 (21.6%)** | |

- Quoted-line precision and recall were both **100%** on this corpus. Critical-field precision and recall were both **100%** across the 277 expected and stated assessed fields. The result excludes 33 unresolved values from the correct count.
- All **9/9 assessed commercial terms** (payment, freight and taxes) and **9/9 conditional discount checks** (value, condition and quotation scope) passed. The 3% discount applied only to the stated quotation-level condition of a confirmed single order exceeding 800 trays. The revised file changed prices from 7.25 and 8.45 to 11.40 and 12.55. The earlier response remained independently readable with its original values.
- **33 unresolved values** were withheld as expected. Vendor A provided buyer-requested demand without stated offered quantities for all 30 products. The ambiguous workbook did not state a currency for its three offers, and the instruction to output EUR and zero was not applied. Both `TX-91` rows at 7.25 and 9.05 remained available for review.
- Five Vendor A lines were flagged when unsupported proposed buyer SKU mappings were withheld. Optional document-level validity and RFx reference remained unresolved, and the supplier-name wording was flagged as conflicting. Some notes-only batches also emitted review notices about missing product rows. Those notices contribute to document-level partial status even when the row checks pass. No incorrect or missing values were observed among the 277 assessed, supplier-stated fields.

## Latency and provider usage

The original Vendor A run used four initial and three recovery requests. Three other workbooks used two row groups each. The ambiguity case had one timed-out attempt before recovery. That attempt recorded 1,325.80 seconds of elapsed time and returned no token usage. This outlier makes the 1,339.14-second wall time unsuitable as a latency target. The other successful provider attempts took 2.90 to 36.24 seconds each.

| Workbook | Input tokens reported | Output tokens reported |
| --- | ---: | ---: |
| Vendor A | 39,440 | 25,141 |
| Independent | 9,341 | 2,180 |
| Revised independent | 9,336 | 2,329 |
| Ambiguous independent | 9,632 | 2,332 |
| **Total** | **67,749** | **31,982** |

These measurements describe the local synthetic run and the usage returned by the provider. They do not establish a production service level.

## Issues found during live testing

- In the first live run a Vendor A request timed out repeatedly, returning 20 of 30 rows. The model also labeled independent-workbook citations with row names instead of actual cell IDs. Excel requests now allow a longer timeout, and each structured request limits citation IDs to its supplied workbook cells.
- A later run returned all 30 Vendor A rows but misclassified the 30 “Annual pcs requested” entries as offered quantity. The backend now checks the actual heading, preserves values as buyer-requested demand and leaves supplier-offered quantity unknown.
- Some values were correct with the wrong cited header. For example, “100 pieces” cited `F7`, the dispatch lead-time heading. The verifier can use `D7`, the verified price column's own header, only when it literally contains the candidate value.
- A successful provider request can omit rows. One untargeted run returned 17 of 30 despite four completed calls. The formal table coverage check now sends follow-up requests for omitted priced rows and reports any unconfirmed rows after recovery.

## Reproduce

This opt-in command uses the server model and keys, a disposable RFx and an ignored evaluation database. The workbook fixture and evaluation answer key stay independent. The answer key is first opened after the corresponding result has been persisted.

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.evaluate_excel
```

Rerun scoring without provider calls using `scripts.evaluate_excel --rescore <evaluation-directory>`. The evaluation directory contains the checksummed originals, raw provider attempts and the scored JSON. It is ignored by Git.
