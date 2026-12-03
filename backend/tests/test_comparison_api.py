from uuid import UUID, uuid4
import pytest
import json
from sqlmodel import Session, select

from app.extraction_schema import DocumentExtraction, Fact
from app.models import AuditEvent, ComparisonSnapshot, ExtractionSourceRun, Invitation, Submission
from test_distribution import API, publish, setup as distribution_setup
from test_sku_mapping_api import prepared_source


@pytest.fixture
def setup(tmp_path):
    yield from distribution_setup.__wrapped__(tmp_path)


def test_comparison_snapshot_is_version_scoped_reproducible_and_exports_same_data(setup):
    app, client, event_id, copilot, vendors = setup
    version_id = publish(client, copilot)["version"]["id"]
    with Session(app.state.engine) as session:
        session.add(Invitation(version_id=UUID(version_id), vendor_id=UUID(vendors[0]["id"]), status="awaiting_response"))
        session.commit()
    base = f"{API}/events/{event_id}/versions/{version_id}/comparison"
    first = client.post(base)
    assert first.status_code == 200, first.text
    first_data = first.json()
    assert len(first_data["data"]["lines"]) == 30
    assert len(first_data["data"]["suppliers"]) == 1
    offer = first_data["data"]["lines"][0]["offers"][0]
    assert offer["status"] == "not_assessed"
    assert offer["normalized_unit_rate"] is None
    assert offer["estimated_line_amount"] is None
    second = client.post(base)
    assert second.status_code == 200
    assert second.json()["snapshot_id"] == first_data["snapshot_id"]
    read = client.get(base + f'/{first_data["snapshot_id"]}')
    assert read.status_code == 200
    assert read.json()["lines"] == first_data["data"]["lines"]
    export = client.get(base + f'/{first_data["snapshot_id"]}/export.csv')
    assert export.status_code == 200
    assert "normalized_unit_rate" in export.text
    assert "line_discount_percent_applied" in export.text
    assert "not_assessed" in export.text
    assert len(export.text.splitlines()) == 31
    assert client.get(f"{API}/events/{event_id}/versions/{uuid4()}/comparison/{first_data['snapshot_id']}").status_code == 404
    with Session(app.state.engine) as session:
        assert len(session.exec(select(ComparisonSnapshot)).all()) == 1
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "comparison_snapshot_created")).all()) == 1


def test_comparison_uses_reviewed_normalization_and_marks_it_stale_after_correction(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = prepared_source(setup)
    mapping = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    normalization = f"{API}/events/{event_id}/responses/{response_id}/normalizations/{run_id}"
    correction = f"{API}/events/{event_id}/responses/{response_id}/quote-review/{run_id}/corrections"
    assert client.post(mapping).status_code == 200
    assert client.post(mapping + "/0/decision", json={"action": "confirm", "rfx_line_id": str(buyer_line_id),
        "reason": "Verified SKU and specifications against buyer requirement."}).status_code == 200
    assert client.post(normalization, json={}).status_code == 200
    with Session(app.state.engine) as session:
        from app.models import Submission
        submission = session.get(Submission, response_id)
        published_version_id = str(submission.version_id)
    base = f"{API}/events/{event_id}/versions/{published_version_id}/comparison"
    before = client.post(base).json()
    line = next(row for row in before["data"]["lines"] if row["line_code"] == "CTN-001")
    offer = next(item for item in line["offers"] if item["vendor_code"] == "SYN-01")
    assert offer["status"] == "ready"
    assert offer["normalized_unit_rate"] == "10"
    assert offer["eligible_for_award"] is False
    assert offer["qualification_status"] == "pending"
    correction_response = client.post(correction, json={"line_index": 0, "field_name": "quoted_price",
        "corrected_value": "20", "reason": "Manual evidence review corrected the source value."})
    assert correction_response.status_code == 200, correction_response.text
    stale = client.post(base).json()
    stale_offer = next(item for row in stale["data"]["lines"] if row["line_code"] == "CTN-001" for item in row["offers"] if item["vendor_code"] == "SYN-01")
    assert stale_offer["status"] == "needs_review"
    assert stale_offer["normalized_unit_rate"] is None
    assert any("recalculate" in message.lower() for message in stale_offer["blockers"])
    assert client.post(normalization, json={}).status_code == 200
    updated = client.post(base).json()
    updated_offer = next(item for row in updated["data"]["lines"] if row["line_code"] == "CTN-001" for item in row["offers"] if item["vendor_code"] == "SYN-01")
    assert updated_offer["status"] == "ready"
    assert updated_offer["normalized_unit_rate"] == "20"
    assert updated["snapshot_id"] != stale["snapshot_id"]


def test_comparison_snapshot_includes_only_currently_accepted_moq_application(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = prepared_source(setup)
    with Session(app.state.engine) as session:
        source = session.get(ExtractionSourceRun, run_id)
        extraction = DocumentExtraction.model_validate_json(source.extraction_json)
        extraction.lines[0] = extraction.lines[0].model_copy(update={
            "minimum_order_quantity": Fact(status="stated", raw_value="MOQ 50 cartons", citations=[]),
        })
        source.extraction_json = extraction.model_dump_json()
        evidence = json.loads(source.evidence_json)
        evidence.append({"field_path": "lines.0.minimum_order_quantity", "validation_status": "checked"})
        source.evidence_json = json.dumps(evidence)
        session.add(source); session.commit()
        submission = session.get(Submission, response_id)
        version_id = str(submission.version_id)
    base = f"{API}/events/{event_id}/responses/{response_id}"
    mapping = f"{base}/sku-mappings/{run_id}"
    assert client.post(mapping).status_code == 200
    assert client.post(mapping + "/0/decision", json={"action": "confirm", "rfx_line_id": str(buyer_line_id),
        "reason": "Buyer verified the exact supplier SKU."}).status_code == 200
    terms = f"{base}/commercial-terms/{run_id}/decisions"
    decision = client.post(terms, json={"field_path": "lines.0.minimum_order_quantity", "action": "accept",
        "scope": "line", "applicability": "Applies to this supplier SKU.", "reason": "Checked explicit MOQ and unit.",
        "application": {"operation": "line_minimum_order_quantity", "quantity": "50", "uom": "finished_carton"}})
    assert decision.status_code == 200, decision.text
    normalization = f"{base}/normalizations/{run_id}"
    assert client.post(normalization, json={}).status_code == 200
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    offer = next(item for row in comparison["data"]["lines"] if row["line_code"] == "CTN-001"
                 for item in row["offers"] if item["vendor_code"] == "SYN-01")
    assert offer["minimum_order_quantity"] == "50.0000"
    assert offer["minimum_order_quantity_status"] == "accepted"
    deferred = client.post(terms, json={"field_path": "lines.0.minimum_order_quantity", "action": "defer",
        "scope": "unknown", "reason": "Supplier must reconfirm the MOQ."})
    assert deferred.status_code == 200
    assert client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()["snapshot_id"] != comparison["snapshot_id"]
