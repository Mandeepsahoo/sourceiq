# SourceIQ Procurement Business Rules

**Status:** Phase 7 extraction observation rules are implemented; calculation and decision rules below remain proposed until later phases. This document does not contain supplier quotes or calculated results.
**Authority:** The assignment's commercial and trust requirements in [ASSIGNMENT.md](./ASSIGNMENT.md) take precedence.

## 1. Core rules

1. AI interprets language; deterministic code performs arithmetic.
2. Unknown is not zero. Missing, ambiguous, unverified, or inapplicable values must remain distinct.
3. Only accepted values with resolved blocking issues can be included in an eligible award.
4. Preserve source value, normalized value, transformation, assumptions, and review decision separately.
5. Label the basis of comparison. Do not describe a partial or pre-tax material comparison as a complete landed-cost comparison.
6. A recommendation is advisory until an authorized buyer reviews and approves it.

## 1A. Phase 7 extraction rules

- Preserve original values and source records. Candidate observations are not buyer-accepted quote data.
- A line-level price needs source-backed line identity and price evidence. Group-level prices stay group-level; the application must not fan them out to buyer SKUs.
- Only a source classified as questionnaire or captured email may create supplier questionnaire-answer observations. Supporting documents can substantiate documentary facts, but document presence does not establish an answer or certificate validity.
- Prior quotes remain unresolved without the cited historical source. Amendment precedence remains unclear unless the supplier explicitly states supersession.
- Image-only values and other unreadable or unsupported evidence stay review-required. No normalization, qualification, award or calculation occurs in the Phase 7 extraction pipeline.

## 2. Quote matching

- Prefer exact supplier identifiers when the identifier is present and reliable.
- Otherwise compare description and specifications against a stable RFQ line ID, using AI only to suggest a match.
- A human must resolve materially ambiguous matches.
- Flag duplicate supplier lines, unmatched extras, and conflicting candidates. Do not silently select one.
- Matching confidence is not evidence that two products are commercially equivalent.
- Store line coverage against the RFQ version, not against the number of rows a supplier happened to provide.

## 3. UOM normalization

Normalize only when the quote basis and requested basis are compatible and the conversion factor is known.

For a quote priced per `N` compatible base units:

```text
base-unit rate = quoted rate / N
```

Example acceptance check from the assignment: ₹4,200 per 100 pieces becomes ₹42 per piece, provided a quoted “piece” is the requested base unit. This is a rule example, not a vendor quote or runtime fixture.

- “Per box” needs an explicit pieces-per-box factor and compatible product basis.
- “Per kg” to per-carton needs an approved weight for that specific SKU.
- If the pack size, weight, or unit definition is missing or incompatible, block normalization and flag the line.
- Never infer SKU weight from another product or use a category average as if it were the actual product weight.

## 4. Currency conversion

For a source currency converted to INR:

```text
INR per base unit = source-currency base-unit rate × INR per source-currency unit
```

Every conversion must retain:

- source currency and target currency;
- rate and direction;
- source and as-of date, or an explicit illustrative demo assumption;
- person/system decision that selected or changed the rate;
- derived result and calculation version.

If no approved FX assumption exists, do not compare currencies as if equivalent. A scenario FX change recalculates derived analysis and is visibly labeled; it does not rewrite the supplier's source quote.

## 5. Discounts, tax, freight, and terms

- Preserve the supplier's original wording and source citation for discounts and terms.
- Apply a discount only after its value, scope (line/vendor/order), conditions, and order are understood and accepted.
- Do not apply a discount twice or apply an order-level discount independently to every line unless the terms specify that behavior.
- Distinguish tax-inclusive from tax-exclusive prices. Do not add tax a second time when included.
- Include freight only when the amount and allocation basis are known and comparable. The current application path supports only buyer-accepted, checked, explicit per-unit line freight whose currency matches the quotation and unit matches the confirmed RFx line; it is displayed separately from material rate. If freight is fixed, location/vendor-level, or otherwise ambiguous, keep it excluded and mark landed cost incomplete.
- Keep vendor-level fixed charges separate unless a valid documented allocation/scenario rule applies.
- Surface MOQ, rebates, capacity, validity, lead time, and payment terms; do not silently assume they do not affect feasibility.
- An extracted MOQ blocks award eligibility until the buyer has checked its evidence, confirmed the SKU mapping, and matched its explicit unit to the RFx line. A confirmed MOQ greater than requested quantity is ineligible; a missing value stays unknown and never becomes zero.
- Geographic award proposals require buyer-confirmed supplier coverage for each nonzero SKU/site allocation. A named location in checked source text is necessary but the buyer reviews its local positive/negative wording; conflicts, deferrals, or missing statements remain unresolved. Geographic allocations use published RFx percentages and reconcile per SKU. They never infer supplier site capability.
- A prior-year term mentioned but not supplied remains unresolved.

## 6. Comparable costs and precision

When all required terms are understood:

```text
base-currency unit rate = normalized source unit rate × FX rate
extended line amount = requested quantity × base-currency unit rate
comparable line amount = extended line amount adjusted for known applicable terms
```

Use decimal arithmetic (or integer minor currency units where appropriate). Keep sufficient precision through intermediate calculations and round only at a documented display/export boundary. The exact rounding rule and currency precision require implementation tests and product-owner confirmation.

The comparison header must state its scope, for example “pre-tax material cost; freight excluded where unknown.” If vendors' bases differ materially, do not rank their totals as directly comparable without resolving or clearly separating the difference.

## 7. Coverage and eligibility

For an RFQ with `N` requested lines:

```text
coverage = count of requested lines with an eligible accepted offer / N
```

An eligible line offer requires:

- a valid match to the requested line;
- a usable accepted price and compatible UOM;
- a valid FX assumption if currencies differ;
- no unresolved blocking exception;
- qualification eligibility when the active scenario requires qualified suppliers.

Coverage is not completeness of every commercial term. Show both line coverage and unresolved commercial issues.

- “Not quoted” is not zero.
- A failed or pending mandatory qualification excludes a vendor from a qualified scenario.
- A missing optional response may remain informational.
- Display excluded offers and why they were excluded.

## 8. Qualification

Rules must be configured from buyer-approved requirements and questionnaire definitions.

- `pass`: sufficient evidence satisfies the explicit rule.
- `fail`: evidence contradicts an explicit mandatory rule or buyer decision records failure.
- `pending`: evidence is missing, ambiguous, expired, or awaiting review.
- Presence of a document is not equivalent to independent verification of its validity.
- For a qualified scenario, pending and failed mandatory criteria are ineligible unless the buyer changes the rule and records that change.

## 9. Award scenarios

### Independent-line split

For each line, choose the lowest comparable eligible accepted offer under the selected filters. This approach assumes lines are independent and does not account for fixed freight, capacity, aggregate rebates, supplier-count limits, or other cross-line dependencies.

If any line has no eligible offer:

- identify it as unawarded;
- report partial coverage and known cost for awarded lines;
- do not call the scenario a complete award;
- block approval as a complete award.

### Single supplier

A supplier is a feasible complete single-vendor option only if it has eligible offers for every requested line and meets all active mandatory qualification and commercial constraints. If only a subset is quoted, show the subset and do not call it a complete award.

### Cross-line constraints

Use OR-Tools only when constraints and data are explicitly modeled and testable. If important terms are not modeled, label the calculation as a simplified scenario rather than a global optimum. Solver feasibility does not replace buyer review.

### Savings

Compare scenarios only on the same line coverage, cost basis, FX assumptions, discount treatment, tax/freight treatment, qualification filters, and data snapshot. Do not calculate savings against an infeasible or incomparable baseline.

## 10. Conversational analysis

- Analyst answers must use current persisted RFQ data and accepted-data snapshots.
- Natural-language interpretation may choose among narrowly scoped, validated read-only tools.
- The backend validates every parameter and scopes every query to the active RFQ.
- Numerical results come from deterministic business functions or safe queries, never model arithmetic alone.
- Answers state relevant assumptions, filters, coverage, missing values, and source references.
- If required evidence is absent, ask a clarifying question or state that the answer cannot be determined.
- Do not special-case known demo prompts or hardcode their answers.

## 11. Change and approval

Corrections, revised supplier submissions, qualification changes, and FX changes must be recorded with before/after values, reason, actor, and timestamp. Dependent calculations are recalculated or marked stale. An award's approval is a buyer action; it does not authorize automatic supplier notification or purchase-order creation.

## 12. Synthetic test dataset boundaries

The generated annual scenario is fictional. Its independently authored quote/questionnaire ground truth and award-scenario expectations live under `backend/tests/fixtures/ground_truth/`. These files may be read by tests only; they are never seed input for quote, questionnaire-response, normalized-quote, qualification-decision, or award tables. Source documents live under `backend/fixtures/source_documents/` and are the only supplier-response evidence intended for future ingestion tests.

The test scenario deliberately includes an inexpensive supplier that fails the mandatory quality-process test, an incomplete 27-line offer with a conditional discount, a complete USD offer, a capacity-limited image quote with ambiguous fields, and a per-kg email with no SKU weights. Any scenario result in test files is an oracle for test assertions only, not a buyer-approved or live recommendation.
