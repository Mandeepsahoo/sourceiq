"""Live, isolated Responses API smoke for the original DOCX, rate-card and EML fixtures."""
import json
import argparse
import tempfile
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.config import Settings
from app.main import create_app
from app.models import ExtractionRun, ExtractionSourceRun
from scripts.generate_demo_data import build_line_items, calculate_historical_rates, seed_reference_data


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "backend" / "fixtures" / "source_documents"
CASES = [
    ("word", "SYN-03_northstar_usd_quotation.docx"),
    ("image", "SYN-04_juniper_printed_rate_card.png"),
    ("email", "SYN-05_cedar_bridge_email.eml"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "qa" / "phase-7" / "live-demo-summary.json")
    parser.add_argument("--supplier-code", help="Optionally limit live extraction to one supplier code prefix.")
    parser.add_argument("--capture-raw", action="store_true", help="Retain raw model outputs in the isolated QA artifact for diagnostics.")
    args = parser.parse_args()
    settings_base = Settings()
    if not settings_base.openai_api_key or not (settings_base.extraction_openai_model or settings_base.openai_model):
        raise SystemExit("Live API smoke unavailable: configure the server OpenAI key and model first.")
    summaries = []
    app = None
    with tempfile.TemporaryDirectory(prefix="sourceiq-phase7-live-") as directory:
        root = Path(directory)
        settings = Settings(database_url=f"sqlite:///{root / 'sourceiq.db'}", supplier_storage_dir=root / "documents")
        items = build_line_items()
        seed_reference_data(items, calculate_historical_rates(items), database_url=settings.database_url)
        app = create_app(settings)
        with TestClient(app) as client:
            opened = client.post("/api/distribution/demo/open")
            assert opened.status_code == 200, opened.text
            event_id, conversation = opened.json()["event_id"], opened.json()["conversation_id"]
            copilot = f"/api/rfx/conversations/{conversation}/draft"
            from datetime import datetime, timedelta, timezone
            deadline = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            saved = client.patch(copilot, json={"response_deadline": deadline})
            assert saved.status_code == 200, saved.text
            published = client.post(f"/api/rfx/conversations/{conversation}/publish", json={"confirm": True})
            assert published.status_code == 200, published.text
            version = published.json()["version"]["id"]
            route = f"/api/distribution/events/{event_id}/versions/{version}"
            vendors = client.get("/api/distribution/vendors").json()
            dispatched = client.post(f"{route}/invitations/dispatch", json={
                "vendor_ids": [vendor["id"] for vendor in vendors], "confirm_simulated_dispatch": True})
            assert dispatched.status_code == 200 and dispatched.json()["sent"] == 5, dispatched.text
            simulated = client.post(f"{route}/responses/simulate", json={})
            assert simulated.status_code == 200 and len(simulated.json()) == 5, simulated.text
            workspace = client.get(route)
            assert workspace.status_code == 200, workspace.text
            inbound = [row for row in workspace.json()["messages"] if row["direction"] == "inbound" and row["submission_id"]]
            assert len(inbound) == 5
            if args.supplier_code:
                inbound = [row for row in inbound if (row["vendor_code"] if "vendor_code" in row else "").startswith(args.supplier_code)]
                if not inbound:
                    # Workspace message payloads expose vendor display names, so resolve the selected code through the supplier endpoint.
                    target = next((vendor for vendor in vendors if vendor["vendor_code"].startswith(args.supplier_code)), None)
                    if not target:
                        raise SystemExit(f"No demo supplier matches {args.supplier_code}.")
                    inbound = [row for row in workspace.json()["messages"] if row["direction"] == "inbound" and
                               row["submission_id"] and row["vendor_name"] == target["display_name"]]
            for message in inbound:
                print(f"Processing supplier response {message['vendor_name']} revision {message['revision_number']}.", flush=True)
                extraction_url = f"/api/distribution/events/{event_id}/responses/{message['submission_id']}/extraction"
                queued = client.post(extraction_url, json={})
                assert queued.status_code == 202, queued.text
                print(f"Completed extraction queue for {message['vendor_name']}; retrieving persisted observations.", flush=True)
                activity = client.get(extraction_url)
                assert activity.status_code == 200, activity.text
                body = activity.json()
                extractions = [(source.get("preview") or {}).get("extraction") for source in body["sources"]]
                evidence = [row for source in body["sources"] if source.get("preview") for row in source["preview"]["evidence"]]
                issues = [issue for source in body["sources"] if source.get("preview") for issue in source["preview"]["issues"]]
                source_details = []
                usage = []
                for source in body["sources"]:
                    preview = source.get("preview") or {}
                    extracted = preview.get("extraction") or {}
                    lines = extracted.get("lines", [])
                    source_details.append({"name": source["name"], "format": source["physical_format"], "role": source["role"],
                        "status": source["status"], "purposes": extracted.get("business_purposes", []),
                        "lines": [{"supplier_item_code": (line.get("supplier_item_code") or {}).get("raw_value"),
                            "buyer_sku": (line.get("referenced_buyer_sku") or {}).get("raw_value"),
                            "description": (line.get("raw_description") or {}).get("raw_value"),
                            "price": (line.get("quoted_price") or {}).get("raw_value"),
                            "currency": (line.get("original_currency") or {}).get("raw_value"),
                            "unit": (line.get("original_pricing_unit") or {}).get("raw_value"),
                            "basis_quantity": (line.get("pricing_basis_quantity") or {}).get("raw_value"),
                            "basis_unit": (line.get("pricing_basis_unit") or {}).get("raw_value")} for line in lines],
                        "questionnaire_answers": [{"candidate_code": answer.get("candidate_buyer_question_code"),
                            "mapping_status": answer.get("mapping_status"), "status": answer.get("answer_status"),
                            "question": (answer.get("question_reference") or {}).get("raw_value"),
                            "answer": (answer.get("original_answer") or {}).get("raw_value")} for answer in extracted.get("questionnaire_answers", [])],
                        "supporting_facts": [{key: (value or {}).get("raw_value") for key, value in fact.items()}
                            for fact in extracted.get("supporting_document_facts", [])],
                        "group_pricing": extracted.get("group_pricing_observations", []),
                        "historical_references": extracted.get("historical_references", []),
                        "amendments": extracted.get("amendment_observations", []),
                        "evidence": [{"field": row["field_path"], "status": row["validation_status"],
                            "segment": row["segment_id"], "location": row["location"]} for row in preview.get("evidence", [])],
                        "issues": preview.get("issues", [])})
                    raw_outputs = []
                    for run in source.get("history", [])[:1]:
                        if run.get("id"):
                            detail_id = run["id"]
                            with Session(app.state.engine) as session:
                                raw = session.get(ExtractionSourceRun, UUID(detail_id))
                                if raw and raw.raw_attempts_json:
                                    attempts = json.loads(raw.raw_attempts_json)
                                    usage.extend(attempts)
                                    if args.capture_raw:
                                        raw_outputs.extend(attempts)
                    if args.capture_raw and raw_outputs:
                        source_details[-1]["raw_provider_attempts"] = raw_outputs
                summaries.append({"supplier": message["vendor_name"], "revision": message["revision_number"],
                    "response_status": body["status"],
                    "sources": source_details,
                    "line_count": sum(len(value["lines"]) for value in extractions if value),
                    "questionnaire_answer_count": sum(len(value["questionnaire_answers"]) for value in extractions if value),
                    "supporting_fact_count": sum(len(value["supporting_document_facts"]) for value in extractions if value),
                    "checked_evidence": sum(row["validation_status"] == "checked" for row in evidence),
                    "unavailable_evidence": sum(row["validation_status"] == "unavailable" for row in evidence),
                    "issues": [{"code": issue["code"], "field_path": issue["field_path"]} for issue in issues],
                    "attempts": [{"model": attempt.get("model"), "latency_ms": attempt.get("latency_ms"),
                        "status": attempt.get("status"), "usage": attempt.get("usage"),
                        "failure_category": attempt.get("failure_category")} for attempt in usage]})
        with Session(app.state.engine) as session:
            persisted = {"persisted_runs": len(session.exec(select(ExtractionRun)).all()),
                         "persisted_source_runs": len(session.exec(select(ExtractionSourceRun)).all())}
        summaries.append(persisted)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(summaries, indent=2), encoding="utf-8")
        print(json.dumps({"output": str(args.output),
            "suppliers": [{"supplier": row.get("supplier"), "response_status": row.get("response_status"),
                "line_count": row.get("line_count"), "questionnaire_answer_count": row.get("questionnaire_answer_count"),
                "supporting_fact_count": row.get("supporting_fact_count"),
                "checked_evidence": row.get("checked_evidence"),
                "issue_count": len(row.get("issues", []))} for row in summaries if row.get("supplier")],
            "persisted": summaries[-1]}, indent=2), flush=True)
        app.state.engine.dispose()


if __name__ == "__main__":
    main()
