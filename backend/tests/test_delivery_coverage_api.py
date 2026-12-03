import json
from uuid import UUID

import pytest
from sqlmodel import Session, select

from app.extraction_schema import CommercialTerms, DocumentExtraction, Fact
from app.models import (AuditEvent, ExtractionSourceRun, SupplierDeliveryCoverageDecision,
                        RFxVersion, Submission)
from app.models import ComparisonSnapshot
from app.rfx_rules import ProcurementBasis
from test_distribution import API, setup as distribution_setup
from test_sku_mapping_api import prepared_source


@pytest.fixture
def setup(tmp_path):
    yield from distribution_setup.__wrapped__(tmp_path)


def source_with_sites(setup, *, checked=True):
    app, client, event_id, response_id, run_id, _ = prepared_source(setup)
    with Session(app.state.engine) as session:
        submission = session.get(Submission, response_id)
        version = session.get(RFxVersion, submission.version_id)
        version.procurement_basis_json = ProcurementBasis(quantity_period="annual", contract_months=12,
            allocations=[{"location": "Gurugram", "percent": "40"},
                         {"location": "Bhiwandi", "percent": "35"},
                         {"location": "Hyderabad", "percent": "25"}]).model_dump_json()
        source = session.get(ExtractionSourceRun, run_id)
        extraction = DocumentExtraction.model_validate_json(source.extraction_json)
        extraction.commercial_terms = CommercialTerms.model_validate({
            **{name: None for name in CommercialTerms.model_fields},
            "delivery_locations": Fact(status="stated",
                raw_value="We deliver to Gurugram and Bhiwandi, but cannot deliver to Hyderabad.", citations=[]),
        })
        source.extraction_json = extraction.model_dump_json()
        evidence = json.loads(source.evidence_json)
        if checked:
            evidence.append({"field_path": "commercial_terms.delivery_locations", "validation_status": "checked"})
        source.evidence_json = json.dumps(evidence)
        session.add(version); session.add(source); session.commit()
    return app, client, event_id, response_id, run_id


def test_delivery_coverage_requires_checked_exact_positive_or_negative_source_context(setup):
    app, client, event_id, response_id, run_id = source_with_sites(setup, checked=False)
    base = f"{API}/events/{event_id}/responses/{response_id}/delivery-coverage/{run_id}"
    initial = client.get(base)
    assert initial.status_code == 200
    assert len(initial.json()["locations"]) == 3
    assert all(row["outcome"] == "review_required" for row in initial.json()["locations"])
    covered_body = {"outcome": "covered", "reason": "Source wording confirms this delivery location."}
    assert client.post(base + "/0", json=covered_body).status_code == 409
    with Session(app.state.engine) as session:
        source = session.get(ExtractionSourceRun, run_id)
        evidence = json.loads(source.evidence_json)
        evidence.append({"field_path": "commercial_terms.delivery_locations", "validation_status": "checked"})
        source.evidence_json = json.dumps(evidence)
        session.add(source); session.commit()
    wrong_polarity = client.post(base + "/2", json=covered_body)
    assert wrong_polarity.status_code == 422
    accepted = client.post(base + "/0", json=covered_body)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["locations"][0]["outcome"] == "covered"
    not_covered = client.post(base + "/2", json={"outcome": "not_covered",
        "reason": "The checked statement expressly excludes Hyderabad."})
    assert not_covered.status_code == 200, not_covered.text
    assert not_covered.json()["locations"][2]["outcome"] == "not_covered"
    deferred = client.post(base + "/1", json={"outcome": "defer",
        "reason": "Supplier must clarify the Bhiwandi delivery commitment."})
    assert deferred.status_code == 200
    assert deferred.json()["locations"][1]["outcome"] == "review_required"
    with Session(app.state.engine) as session:
        decisions = session.exec(select(SupplierDeliveryCoverageDecision)).all()
        audit = session.exec(select(AuditEvent).where(AuditEvent.entity_type == "supplier_delivery_coverage")).all()
        assert len(decisions) == len(audit) == 3
        submission = session.get(Submission, response_id)
        version_id = submission.version_id
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison")
    assert comparison.status_code == 200, comparison.text
    coverage = {row["location"]: row for row in comparison.json()["data"]["suppliers"][0]["delivery_coverage"]}
    assert coverage["Gurugram"]["outcome"] == "covered"
    assert coverage["Bhiwandi"]["outcome"] == "review_required"
    assert coverage["Hyderabad"]["outcome"] == "not_covered"
    assert "cannot deliver" in coverage["Hyderabad"]["raw_source_value"]
    with Session(app.state.engine) as session:
        snapshot = session.get(ComparisonSnapshot, UUID(comparison.json()["snapshot_id"]))
        assert "delivery_coverage" in snapshot.data_json
    revoked = client.post(base + "/0", json={"outcome": "defer",
        "reason": "Supplier must reconfirm before any geographic award."})
    assert revoked.status_code == 200
    refreshed = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison")
    assert refreshed.status_code == 200
    assert refreshed.json()["snapshot_id"] != comparison.json()["snapshot_id"]
    current = {row["location"]: row["outcome"] for row in refreshed.json()["data"]["suppliers"][0]["delivery_coverage"]}
    assert current["Gurugram"] == "review_required"


def test_delivery_coverage_does_not_allow_locations_outside_published_rfx(setup):
    _, client, event_id, response_id, run_id = source_with_sites(setup)
    base = f"{API}/events/{event_id}/responses/{response_id}/delivery-coverage/{run_id}"
    assert client.post(base + "/3", json={"outcome": "covered", "reason": "This location should not be accepted."}).status_code == 404
