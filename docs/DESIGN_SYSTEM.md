# SourceIQ Design System

**Status:** The desktop-first shell and split-screen conversational RFx draft are implemented. Supplier intake, evidence review, comparison, analyst, and award screens remain future work.
**Audience:** Category Buyer first; VP of Procurement reviewing the same decision evidence.

## 1. Design principles

1. **Evidence beside the claim:** make it easy to inspect the original source behind an extracted value.
2. **Uncertainty is visible:** missing, ambiguous, pending, corrected, and failed states must not look like accepted values.
3. **Comparison before decoration:** optimize the dense 30-line by five-vendor comparison for scanning and accurate reading.
4. **AI is an assistant, not an authority:** distinguish generated suggestions from buyer-approved content.
5. **Plain language:** explain procurement concepts and calculation limitations in familiar words.
6. **Same numbers everywhere:** UI, charts, and exports must come from the same calculated result.

## 2. Information architecture

Suggested primary navigation:

- Sourcing events
- RFQ and vendors
- Submissions and review
- Comparison
- Analyst
- Award scenarios

Within a sourcing event, show a compact progress indicator for RFQ, responses, review, comparison, and award. Progress indicates workflow state, not a claim that AI work is correct.

## 3. Key screens

### RFQ draft

- Conversational prompt and assistant response alongside editable structured fields.
- Clear labels for buyer-provided values, AI suggestions, and unresolved requirements.
- A review summary before the explicit publish action.
- Version history after changes to a published RFQ.

### Submission inbox

- Vendor, received/revision state, file types, processing status, and actionable error.
- Simulated send/receipt labels where delivery is not real.
- Supporting-document list and direct original-file access.

### Evidence review

- Source preview on one side and extracted fields on the other.
- Source location references and raw supplier wording.
- Field-level accept, correct, or leave unresolved actions.
- Correction reason and prior value available in history.

### Comparison

- 30 stable RFQ rows and five vendor columns.
- Sticky line identity/specification and vendor headers for a wide matrix.
- Per-cell original price, normalized price, extension, review state, and evidence affordance.
- Clear “not quoted,” “needs review,” and “not comparable” presentations.
- Vendor-level coverage, questionnaire/qualification, commercial terms, and documents.
- Totals only with an explicit basis and visible exclusions.

### Analyst

- Conversation history scoped to the active event.
- Structured tables and charts tied to the exact result snapshot.
- Visible filters and assumptions, including FX scenario changes.
- Source links and a way to inspect tool-derived detail.

### Award review

- Scenario objective and eligibility constraints in plain language.
- Per-line allocation, unawarded lines, coverage, totals, exclusions, and limitations.
- Approval disabled for a claimed complete award when required lines are uncovered or blockers remain.
- Explicit buyer action for approval; no autonomous award dispatch.

## 4. Visual language and tokens

Use a calm, neutral procurement workspace: clear typography, restrained color, strong data hierarchy, and sufficient whitespace around decision actions. The logo, brand palette, and final font are product-owner decisions; do not invent brand assets.

Define tokens centrally for:

- page and panel backgrounds;
- primary and secondary text;
- borders and focus rings;
- primary action and destructive action;
- success, warning, error, and informational states;
- spacing, radius, elevation, and type scale.

Tailwind CSS and shadcn/ui should consume the same tokens rather than creating one-off values per screen.

## 5. Status and color rules

Never convey status using color alone. Pair color with text and, where useful, a familiar icon.

| Status | Suggested treatment | Required label |
|---|---|---|
| Accepted/pass | Subtle green accent | “Accepted” or “Pass” |
| Needs review/pending | Amber accent | “Needs review” or “Pending” |
| Failed/blocking | Red accent | “Failed” or a specific blocking reason |
| Informational | Neutral blue/gray accent | Plain-language informational state |
| Missing/not quoted | Neutral empty state, not red by default | “Not quoted” or “Missing” |
| Corrected | Distinct badge/history marker | “Corrected” |
| Simulated | Neutral notice | “Simulated—not sent” |

## 6. Content and interaction patterns

- Use precise numbers with units and currency codes; keep original and normalized values visibly distinct.
- Put calculation basis and assumptions near totals, not only in a help page.
- Show confidence, if at all, as advisory and never as a substitute for evidence.
- Confirm publication, corrections, and award approval; allow safe navigation away from unsubmitted draft work.
- Use an explicit empty state to explain the next action.
- Provide loading, retry, and failure states for AI and file processing.
- Preserve context when moving from a comparison cell to its source document.

## 7. Accessibility

- Meet WCAG AA contrast as a target for text and interactive controls.
- Support keyboard access to navigation, grid actions, dialogs, and evidence links.
- Provide focus indicators, semantic headings, visible labels, and screen-reader status announcements.
- Do not require hover to discover evidence or exception details.
- For a dense comparison grid, support keyboard navigation and a readable non-grid fallback or equivalent accessible table semantics.
- Make charts available as labeled tables or text summaries.

## 8. Responsive behavior

The initial experience is desktop-first because the buyer must review a wide comparison and source documents. On narrower screens, preserve core actions and evidence but switch the wide matrix to a vendor-by-vendor or line-detail view rather than shrinking text until it is unreadable. Mobile-specific supplier response capabilities are not required for the initial prototype.

## 9. Component guidance

Prefer shared components for status badges, evidence references, assumption callouts, price displays, coverage summaries, exception panels, and confirmation dialogs. shadcn/ui components can be adapted, but procurement-specific meanings and accessibility must remain consistent.
