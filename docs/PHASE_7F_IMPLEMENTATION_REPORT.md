# Phase 7F — Extraction evaluation

**Status:** Independent offline evaluation is implemented; the final full live pass is incomplete due provider rate limits.

## Evaluation design

`backend/tests/evaluate_phase7_live.py` compares a live-smoke artifact with the separate synthetic ground-truth manifest. It reports candidate row counts, raw price multiset matches, currency, pricing-unit, checked/unavailable/invalid evidence, source-code matches where explicit, and questionnaire code/exact-text coverage. It does not load the oracle into the application, infer SKU mapping, normalize prices or count an abstention as correct.

## Measurements

- Earlier complete real-API run (`gpt-5.4-mini-2026-03-17`, 20 persisted source runs in an isolated temporary DB): 97/112 expected row candidates (86.61% count recall; no excess row count); 95/97 raw prices matched the expected price-value multiset (97.94%); currency and pricing unit 97/97; 75/75 questionnaire answers exact. Evidence: 1,434 checked, 197 visual/unavailable, 63 invalid. These counts exclude the Cedar itemized email lines, which were recovered in a separate targeted run.
- Targeted Cedar live recovery: 15/15 rows; 15/15 raw prices, currencies, pricing units and source codes exact; questionnaire 15/15 exact. Evidence: 140 checked and 17 invalid.
- Latest five-supplier final-code run: 29/112 row candidates and 27/29 raw price multiset matches. The run had 114 HTTP 429 rate-limit attempts and one timeout across the 20 sources. Only 14 attempts returned provider models (`gpt-5.4-mini-2026-03-17`); latest outputs therefore do not constitute a completed five-supplier replay. 30/75 questionnaire answers were present before provider failures stopped the last three suppliers.
- The latest image source produced 9/10 expected row candidates, 7/9 exact raw prices, 9/9 currencies and units; all 227 evidence fields remained unavailable for text verification.

Latency and token values are per attempt and vary by run. The prior full pass recorded 353,647 total tokens across 35 model responses (plus one timeout). The targeted Cedar run recorded 62,469 tokens across eight model responses. The rate-limited run recorded 122,996 tokens from 14 model responses and 129 total attempts. These are synthetic demonstration measurements, not production accuracy estimates.

Detailed per-supplier artifacts and outputs are under [`qa/phase-7`](qa/phase-7/). The runs used different isolated databases; cross-run totals must not be represented as one successful integrated transaction.
