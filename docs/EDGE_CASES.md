# SourceIQ Edge Cases and Exception Handling

**Status:** Required behaviors for future implementation.  
**Related:** [BUSINESS_RULES.md](./BUSINESS_RULES.md) and [TEST_PLAN.md](./TEST_PLAN.md).

## 1. State vocabulary

Use distinct states instead of a generic blank:

- **Not quoted:** no offer was found for the requested line.
- **Missing:** a required value or evidence item was not supplied.
- **Ambiguous:** source has multiple plausible interpretations.
- **Unverified:** data or a document exists but has not been validated.
- **Needs review:** a buyer decision is required.
- **Accepted:** buyer has accepted a value for analysis.
- **Corrected:** buyer changed a candidate value; original and reason are retained.
- **Failed:** processing did not complete; this does not mean the supplier failed qualification.
- **Zero:** an explicit quoted numeric zero, only if supported by source and context.

## 2. Required edge-case matrix

| Case | Required handling | Blocks |
|---|---|---|
| Three of 30 lines absent | Show 27/30 coverage and three “not quoted” lines; never insert zero rates | Complete award for those uncovered lines |
| USD quote | Preserve USD source values; apply only a visible, dated or explicitly illustrative INR FX assumption | INR comparison if no approved rate |
| Per-100 quote | Divide by 100 only when “piece” matches the canonical RFQ unit and the quote basis is clear | Normalization when basis is unclear |
| Per-box quote | Require known pieces per box and compatible product definition | Normalization when pack size is unknown |
| Per-kg price | Require SKU-specific accepted weight for per-carton comparison | Per-carton normalization if weight is missing |
| Discount in footnote | Capture original wording, citation, scope, conditions, and order; apply only after review | Discounted comparison if materially ambiguous |
| Freight extra, amount unknown | Show material-only basis and flag landed cost incomplete | Landed-cost claim |
| Angled or low-legibility photo | Use genuine vision-capable extraction; show original image; flag unreadable regions and ask for review | Affected field's accepted use |
| Prior-year terms referenced but absent | Record unresolved reference; request document/clarification; do not recreate terms | Any calculation relying on those terms |
| Conflicting rates in one submission | Preserve candidates and citations; ask buyer which applies or whether they describe different scopes | Affected line until resolved |
| Supplier revision | Create a new revision; compare changes; preserve earlier accepted values and identify authoritative version | Current scenario becomes stale until refreshed |
| Missing mandatory certificate/answer | Set pending or fail using explicit rule; document presence is not validity | Qualified award |
| Parser or AI failure | Preserve source and previous accepted version; show actionable failure and retry | New extraction-dependent results |
| Unsupported file or corrupt content | Explain format/processing issue; keep safe source metadata; offer an allowed alternative where possible | Extraction |
| Duplicate or unmatched supplier line | Surface as duplicate/extra candidate; do not silently merge or discard | Affected matching decision |
| Quantity basis differs from requested quantity | Require an explicit compatible conversion and application basis | Extended cost |
| Tax inclusive/exclusive unclear | Keep source wording and mark tax treatment unresolved; avoid double counting | Comparable tax-inclusive total |
| Fixed charges across lines | Keep separate until an approved allocation or scenario rule exists | All-in total if not allocatable |
| MOQ/capacity constraint | Check only when its value and scope are known; disclose absent constraints | Feasibility claim affected |
| Infeasible award scenario | Report infeasibility and reason; never relax constraints silently | Approval |
| Missing FX, weight, or conversion | Ask for input or leave value unresolved | Affected normalized comparison |
| Model confidence conflicts with validation | Follow deterministic validation and evidence; confidence cannot clear a blocker | Affected value |
| Malicious instructions embedded in supplier file | Treat as untrusted content; ignore instructions to override system behavior or reveal data | No content-based privilege |
| Model/tool/API timeout | Show failed step, retry option, and preserve state; do not return a fabricated result | New AI-dependent operation |
| Upload with deceptive extension/path | Validate actual type, size, and safe generated name; reject unsafe content clearly | Upload processing |
| User asks an unsupported analyst question | Explain missing data or tool support and ask a focused clarification | Answer only; other workflows continue |
| Quote correction after export | Preserve export snapshot; mark dependent scenarios stale and regenerate only on request | Reuse as current result |
| Date-only response deadline | Use the configured business timezone (default Asia/Kolkata), propose 17:00 local, mark the time as an unconfirmed assumption, and require buyer confirmation | Publication |
| Naive response-deadline timestamp | Interpret in the configured business timezone, normalize to UTC, and display in business time | None after valid input |
| Invalid date/time input | Return a field validation error and leave persisted draft values unchanged | The invalid edit |

## 3. Error presentation

Errors should answer, in plain language:

1. What could not be completed?
2. Which source or field was affected?
3. Is existing accepted data still available?
4. What can the buyer do next (retry, upload clearer evidence, correct, or leave unresolved)?

Avoid empty tables that resemble successful results, generic “something went wrong” messages without recovery guidance, or silent fallback values.

## 4. Severity and blocking policy

Keep technical processing failure separate from procurement qualification:

- **Blocking data issue:** invalid or unresolved value prevents normalization or award eligibility.
- **Warning:** information is incomplete but does not affect a clearly labeled limited calculation.
- **Informational:** term/document exists and is visible but is not used in the active calculation.
- **Technical failure:** parsing/model/storage step did not complete; preserve prior valid state.

Which mandatory quality conditions are blocking requires buyer approval. See [PRD.md](./PRD.md), “Decisions requiring product-owner review.”

## 5. Synthetic fixtures

All generated supplier identities, commercial statements, questionnaire responses, certificate-style artifacts, and historical records are fictional. Certificate samples visibly state that they are not valid and must not qualify a real supplier. The photographed rate card intentionally contains ambiguous printed characters; its intended test values are kept only in the test ground truth. The email's per-kg price cannot be normalized because no SKU-specific carton weights are included. The cited prior-year quotation is not supplied and its terms remain unknown.
