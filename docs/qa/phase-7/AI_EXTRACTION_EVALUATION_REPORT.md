# Phase 7 live AI extraction evaluation

**Dataset:** `corrugated-annual-demo-v1` synthetic supplier set  
**Configured model observed:** `gpt-5.4-mini-2026-03-17`  
**Scope:** raw extraction observations only; no normalization or final SKU mapping.

## Method

The offline scorer is [`backend/tests/evaluate_phase7_live.py`](../../../backend/tests/evaluate_phase7_live.py). It reads the independent ground-truth manifest after extraction. It compares expected row counts, raw price values as a multiset, currency, pricing-unit categories, explicit source-code matches where present, and exact questionnaire answer text. Count precision/recall is not a semantic row-matching score. Because Phase 7 explicitly defers final SKU mapping, a matching price value is not asserted to belong to a specific canonical SKU unless the source itself says so. Checked/unavailable/invalid counts come from the extraction evidence checker; invalid and unavailable values are not counted as checked.

## Earlier complete five-supplier live run

The real configured Responses API processed 20 supplier sources in an isolated temporary SQLite database. Its run artifact is [`live-demo-summary.json`](live-demo-summary.json), with metrics in [`live-demo-successful-run-evaluation.json`](live-demo-successful-run-evaluation.json).

| Primary source | Expected rows | Extracted candidates | Exact raw price values | Currency | Pricing unit | Evidence checked / invalid / unavailable |
|---|---:|---:|---:|---:|---:|---:|
| Aster Vale XLSX | 30 | 30 | 30/30 | 30/30 | 30/30 | 463 / 12 / 0 |
| Morrowline PDF | 27 | 27 | 27/27 | 27/27 | 27/27 | 414 / 1 / 0 |
| Northstar DOCX | 30 | 30 | 30/30 | 30/30 | 30/30 | 552 / 39 / 0 |
| Juniper image (earlier candidate output) | 10 | 10 | 8/10 | 10/10 | 10/10 | 0 / 0 / 197 |
| Cedar email body | 15 | 0 | — | — | — | 5 / 11 / 0 |
| **Total** | **112** | **97** | **95/97** | **97/97** | **97/97** | **1,434 / 63 / 197** |

The earlier pass therefore achieved **86.61% row-count recall** with no excess row count, **97.94% raw price multiset accuracy**, and 100% currency/unit matches among extracted candidates. This does not establish SKU-level accuracy. The image evidence was unavailable to text verification, and the earlier image identity guard had removed line descriptions/codes; the 10 count should be treated as candidate-row count only. The separate questionnaire documents yielded 75/75 expected answers with exact source wording. Provider attempts recorded 353,647 total tokens over 35 model responses and one timeout.

## Cedar itemized-email recovery

The original captured email explicitly lists 15 SKU-coded price rows. The first live structured response omitted the rows, so a focused real-model recovery was added and bounded. In the targeted Cedar run artifact [`live-cedar-final.json`](live-cedar-final.json), the output scored 15/15 line candidates, 15/15 raw prices, 15/15 INR currencies, 15/15 per-kg units and 15/15 source codes. Its questionnaire document scored 15/15 exact answers. Evidence was 140 checked, 17 invalid, and no visual-only fields. This was a separate isolated live run and still showed a stale partial-extraction issue; the final code now clears that specific stale note when all candidate rows are confirmed, covered by automated tests but not rerun live after the code change.

## Latest final-code full replay

[`live-demo-final.json`](live-demo-final.json) is the latest full five-supplier run. It persisted 20 extraction and 20 source-run records in its temporary database but encountered 114 HTTP 429 rate-limit attempts and one timeout. It produced 29 candidate rows and 27/29 exact raw price values; the final supplier sources did not finish. Aggregate evidence was 280 checked, 227 unavailable, 21 invalid. Usage from the 14 returned model attempts was 122,996 tokens. This is a failed/incomplete live integration run, not a successful release run.

The latest Juniper image returned 9/10 expected rows, 7/9 exact prices, and 9/9 currency/unit values. Its 227 field evidence references were all unavailable for exact-text verification. The missing CTN-030 row remains unresolved and must be inspected in the original image. Two printed values are intentionally ambiguous in the independent test oracle; the system does not treat their AI candidates as verified.

The final code now honors `Retry-After` and provider request/token reset headers with a bounded retry policy. Its regression test passes, but the real provider account remained rate-limited and no successful full live replay occurred after this change.

## Unresolved examples

- **Email classification:** the first Cedar result labeled the explicit 15-row list as notes/group-level pricing rather than SKU lines. Focused recovery now retrieves 15 rows, but some non-line commercial/history citations remain invalid and need review.
- **Image:** one expected rate-card row is missing in the latest run; image evidence cannot be checked against exact extracted text.
- **Cross-source role:** prior runs proposed questionnaire answers from quotation/supporting-document sources. The final deterministic role guard rejects those proposals and asks for reclassification/reprocessing; the final five-supplier run did not complete after this change due 429s.
- **Invalid citations:** 63 in the earlier five-supplier pass and 17 in targeted Cedar remained invalid in the checker; they are visible and excluded from “checked” counts.

## Reproduction

With the server-side OpenAI key/model configured, run from the repository root:

```powershell
$env:PYTHONPATH = 'F:\sourceiq\backend'
.\.venv\Scripts\python.exe backend/scripts/smoke_phase7_formats.py --output docs/qa/phase-7/live-replay.json
.\.venv\Scripts\python.exe backend/tests/evaluate_phase7_live.py docs/qa/phase-7/live-replay.json --output docs/qa/phase-7/live-replay-evaluation.json
```

The smoke creates a temporary database, reads but does not alter original fixtures, and removes the temporary persistence after writing a synthetic QA artifact. Evaluation must be run only after extraction has finished. The independent truth manifest is not provided to runtime requests.
