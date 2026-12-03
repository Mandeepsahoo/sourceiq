# Phase 15 Submission Readiness Package

**Status:** Documentation and demo runbook prepared; final submission/release is **NO-GO**.  
**Date:** 2026-12-03

## Verified demo assets

- Synthetic source files live under `backend/fixtures/` and are not to be edited to improve extraction results.
- Independent evaluation truth remains under `backend/tests/fixtures/ground_truth/` and is QA-only; runtime application code must not read it.
- The Phase 7 exit and evaluation reports describe partial real-provider measurements and remaining evidence issues. A complete successful five-supplier replay is not verified.
- The Golden RFQ is user data. Do not reset/reseed the working database or publish/revise the Golden record for demonstration. Use a disposable copy/database for the walk-through.

## Reproducible local start

Use repository instructions in `README.md`; the frontend dev server is expected on port **5174** and backend on the configured local API port. Before starting against any database, confirm `DATABASE_URL` points to an isolated demo database. Never use `scripts/reset_demo.py` against the user's working database. Keep OpenAI credentials in backend environment only. If provider access is unavailable, show the explicit unavailable/retry state and label any recorded model outputs as previously captured evidence.

```powershell
Set-Location F:\sourceiq\backend
..\.venv\Scripts\python.exe -m pytest tests -q

Set-Location F:\sourceiq\frontend
npm run build
npm run dev -- --port 5174 --strictPort
```

The latest backend suite result (December 3, 2026) is **197 passed** with one Starlette/httpx TestClient deprecation warning (137.25 seconds). The frontend TypeScript check and production build passed with 1,610 modules (372.95 kB JS; 107.50 kB gzip). For buyer testing, a hidden local backend and Vite dev server were started on 8002/5176 using a SQLite backup and copied supplier objects under ignored `backend/data/`; health and page requests returned HTTP 200 and the CORS origin was verified. This checks connectivity only; it is not a browser walkthrough, Golden RFQ UAT or live OpenAI result.

## Walk-through storyboard

The step-by-step PM narration, exact analyst prompts, recording stop conditions and demo-data caveats are in [DEMO_NARRATION_SCRIPT.md](DEMO_NARRATION_SCRIPT.md). It is a script only; the assignment's recording has not been made.

1. Open the synthetic published RFx and show the exact version and response deadline.
2. Show supplier distribution and original response inbox; retain the original workbook/email/PDF/image bytes.
3. Show extraction candidates with source evidence and explicitly review-required/ambiguous values.
4. Show buyer-confirmed SKU mappings, reviewed commercial corrections, currency/UOM assumptions and qualification answers.
5. Build the immutable comparison snapshot; explain raw amounts, deterministic normalized rates, excluded terms, missing offers and qualification blockers.
6. Ask an analyst question about a real line/vendor code. Show the pinned snapshot fingerprint, persisted turn, selected read-only tool result and source-run/normalization references. If live API is unavailable, disclose it.
7. Build single-supplier and per-line award proposals. Show partial scenario blockers and that stale data prevents approval. Approval is a buyer-recorded proposal decision; no supplier award is sent.
8. Show audit/history and the known limitations. Do not present partial metrics as complete accuracy or savings.

## Required evidence still to collect

- Phase 14 browser screenshots and responsive/accessibility interaction checks in the buyer-selected Chrome session.
- Live OpenAI analyst interaction plus grounded follow-up and usage/latency record.
- Final-source five-supplier Phase 7 replay with independent evaluation and evidence review.
- Full Golden RFQ workflow in an isolated database, reconciled to expected requirements. (The current MOQ slice has isolated regression coverage only.)
- Fresh database setup, migration and backup/restore verification.
- Security/authentication/tenant-boundary decision before any multi-user or externally reachable deployment.
- Human-created recording; no recording file exists from this execution.

## Architecture and release note

The existing stack remains React/TypeScript/Vite, FastAPI, SQLModel/SQLite and server-side OpenAI Responses API. Phase 8–12 additions are additive services, tables and review surfaces. Phase 10 uses pinned comparison snapshots and typed allowlisted tools; Phase 11 calculates proposals deterministically. Current code and reports remain in an uncommitted working tree; no Git checkpoint, tag or remote push was created in this continuation.

## Final assessment

Submission materials are drafted, but Phase 15 completion and production release cannot be claimed. Upstream live-provider/browser/evidence and authorization issues remain release blockers. See [Phase 13 QA report](PHASE_13_QA_REPORT.md), [Phase 7 exit report](PHASE_7_EXIT_REPORT.md), and [execution tracker](PHASE_8_TO_15_EXECUTION_TRACKER.md).
