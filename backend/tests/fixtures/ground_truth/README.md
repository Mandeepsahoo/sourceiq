# Test-only Ground Truth

Files in this directory are independent synthetic expected values for extraction and scenario-consistency tests. They are **not application data**, are **not loaded into SQLite**, and must never be supplied to AI extraction or analyst-answer code.

- `synthetic_ground_truth.json` records intended source values and independently authored extraction expectations, including deliberately ambiguous image values.
- `award_scenario_expectations.json` records test-only assumptions and expected scenario relationships. It is not a live award, a buyer-approved decision, or an API response.
- Runtime ingestion must use only uploaded/source documents and the buyer's accepted review decisions.
- Rebuild these manifests with `python -m scripts.generate_demo_data` from the backend directory.
