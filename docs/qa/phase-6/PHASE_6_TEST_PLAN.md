# Phase 6 independent release test plan

Audit F01 and F02 of the Aerchain assignment and the approved Phase 6 scope. Confirm buyer approval, vendor selection, exact snapshot and artifact content, confidential-data exclusion, five isolated simulated deliveries, safe recovery and original-format supplier intake. Recheck the Phase 5 co-pilot against the configured Responses API. Treat the Golden RFQ and the synthetic fixture replay as distinct evidence.

## Scope and architecture

The React/Vite buyer workspace uses FastAPI. The existing co-pilot validates draft changes and publishes an immutable SQLite version after explicit confirmation. Phase 6 adds an internal simulated outbox, an inbox, hash-addressed originals, and a handoff linked to the event, version and supplier. Confirmed publication and confirmed simulated dispatch are independent. A supplier login, SMTP delivery, extraction, normalization and awards are outside this release. Test artifact confidentiality, event and document scoping, and the simulated message contract independently of any future supplier portal.

## Method and sequence

1. Enumerate every identified A–W case and classify scope before execution. Assign release-critical priority to approval, snapshot integrity, source reconciliation, confidentiality, RFx isolation, five-vendor distribution, recovery and the previous critical Phase 5 regressions.
2. Inspect the working SQLite database read-only and record the published Golden baseline. Recover workbook identity through persisted metadata and file hashes. Compare the retained buyer fixture and record original-source limitations separately.
3. Copy the repository backend to a disposable directory for the full test suite. Use isolated SQLite, loopback Vite and FastAPI, server-side credentials and the unchanged configured model for live tests. For the Golden distribution rehearsal, clone the database and redirect all stored supplier objects to a disposable location. Do not publish, dispatch or import in the working workspace.
4. Exercise the independent API and browser traces and reconcile counts with SQLite. Test IT and safety cases, validation, safe routing and file handling, controlled provider/storage failures, replay and cross-event isolation. Time representative requests against the same local setup. Store redacted evidence in `audit-evidence/`.
5. Review defects, assign release impact and report test coverage, execution and pass rate using explicitly recorded outcomes. Prior implementation evidence remains historical unless rerun or independently inspected. Unverified original workbook results remain blocked.

## Entry and exit criteria

Entry requires readable implementation, synthetic fixtures, a read-only Golden baseline and isolated test services. The release gate requires all applicable P0 cases to pass, original-source and golden field reconciliation, complete five-vendor distribution, buyer approval and version integrity, no disclosure of confidential information, verified recovery, and a real-provider Phase 5 regression. The audit may conclude No-Go with quantified coverage and blockers. Findings require approval before any production changes.
