# Phase 6 AI and Phase 5 regression report

A fresh browser journey on the Phase 6 source exercised the existing Phase 5 buyer co-pilot on isolated FastAPI, Vite and SQLite. The configured Responses API returned 20 completed calls using `gpt-5.4-mini-2026-03-17` with no model override. The provider trace covers the buyer reply, attachment intent and column mapping schemas. It records only synthetic run metadata. [Browser replay](audit-evidence/live-phase5-browser.txt) · [Provider response metadata](audit-evidence/live-phase5/runtime/browser-provider.jsonl)

| Regression | Observed outcome |
| --- | --- |
| BUG-P5-001 datetime handling | Original UAT brief persisted 10 December 2026 at 12:30 UTC for 18:00 IST. The narrow follow-up deadline edit passed, along with restart persistence. A separate manual explicit-null regression remains open in Phase 6. |
| BUG-P5-002 structured-output validation | Exact detailed buyer brief persisted all 14 supported field groups in the live run. The fresh backend suite executed scripted validation, recovery and invalid-field tests. |
| BUG-P5-003 procurement row reconciliation | Canonical generated buyer workbook saved exactly 30 matching rows after the buyer submitted the attachment. The historical original workbook remains unavailable, so exact original-source replay stays blocked. |
| BUG-P5-004 attachment staging | Staging preserved the message and draft and disabled Send during transfer. Remove/re-upload worked. A double click created one buyer/assistant pair. |
| BUG-P5-005 attachment context | Accepted turn had the staged attachment identity. The actual Responses trace included the attachment-intent and buyer workbook mapping calls. The accepted import retained source worksheet and row references. |
| Draft edits and context | Duration, payment, locations, deadline, questionnaire add/required/delete, missing supplier history and read-only summary passed against saved data. Refresh, backend restart and a fresh browser restored the draft. |
| Independent quantity clarification | For an isolated laptop SKU, the live co-pilot asked the buyer to choose between 100 and 160 and clarify annual versus full-term basis. It preserved the original draft while waiting and then saved the buyer-approved annual quantity of 160 without changing the other checked fields. [Independent live turns](audit-evidence/live-quantity-evidence.jsonl) |
| Persisted published RFQ | The published no-write guard protected the snapshot. A read-only inquiry on a published RFQ returned HTTP 409 before OpenAI could summarize either issued requirements or invitation status. [P6-AUD-05](PHASE_6_DEFECT_REGISTER.md#p6-aud-05--published-co-pilot-cannot-answer-read-only-rfq-questions) |

The 84-test backend suite includes synthetic provider-failure and retry tests. The live run did not induce a real OpenAI service failure. Independent deterministic publication and invitation state checks used disposable databases. [Fresh backend results](audit-evidence/backend-results.txt)
