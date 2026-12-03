from uuid import UUID
import csv
from decimal import Decimal
from io import StringIO
import json

import pytest
from sqlmodel import Session, select

from app.comparison import ComparisonData, SupplierDeliveryCoverage
from app.models import Allocation, AllocationSiteQuantity, AuditEvent, AwardScenario, ComparisonSnapshot, Invitation, RFxVersion
from app.rfx_rules import ProcurementBasis
from test_distribution import API, publish, setup as distribution_setup


@pytest.fixture
def setup(tmp_path):
    yield from distribution_setup.__wrapped__(tmp_path)


def test_incomplete_scenario_is_persisted_but_cannot_be_approved(setup, monkeypatch):
    app, client, event_id, copilot, vendors = setup
    version_id = publish(client, copilot)["version"]["id"]
    with Session(app.state.engine) as session:
        session.add(Invitation(version_id=UUID(version_id), vendor_id=UUID(vendors[0]["id"]), status="awaiting_response"))
        session.commit()
    snapshot = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    base = f"{API}/events/{event_id}/versions/{version_id}/comparison/{snapshot['snapshot_id']}/award-scenarios"
    created = client.post(base, json={"strategy": "lowest_eligible_per_line"})
    assert created.status_code == 200, created.text
    row = created.json()
    assert row["completeness"] == "partial"
    assert row["total_cost"] is None
    assert row["allocations"] == []
    import app.award_api as award_api
    from app.comparison import ComparisonData
    monkeypatch.setattr(award_api, "_build", lambda *_: (ComparisonData.model_validate(snapshot["data"]), "changed-fingerprint"))
    stale = client.post(base + f"/{row['id']}/approve", json={"reason": "Checking stale snapshot protection."})
    assert stale.status_code == 409 and "stale" in stale.json()["error"]["message"].lower()
    monkeypatch.setattr(award_api, "_build", lambda *_: (ComparisonData.model_validate(snapshot["data"]), snapshot["fingerprint"]))
    incomplete = client.post(base + f"/{row['id']}/approve", json={"reason": "Buyer reviewed this scenario."})
    assert incomplete.status_code == 409 and "incomplete" in incomplete.json()["error"]["message"].lower()
    with Session(app.state.engine) as session:
        scenarios = session.exec(select(AwardScenario)).all()
        assert len(scenarios) == 1 and scenarios[0].approval_status == "proposed"
        assert session.exec(select(Allocation)).all() == []
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "award_scenario_proposed")).all()) == 1


def test_complete_buyer_reviewed_proposal_requires_and_records_approval(setup, monkeypatch):
    app, client, event_id, copilot, vendors = setup
    version_id = publish(client, copilot)["version"]["id"]
    with Session(app.state.engine) as session:
        session.add(Invitation(version_id=UUID(version_id), vendor_id=UUID(vendors[0]["id"]), status="awaiting_response"))
        session.commit()
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    snapshot_id = UUID(comparison["snapshot_id"])
    data = ComparisonData.model_validate(comparison["data"])
    supplier = data.suppliers[0]
    supplier.response_status = "received"; supplier.qualification_status = "pass"
    for line in data.lines:
        offer = line.offers[0]
        offer.status = "ready"; offer.qualification_status = "pass"; offer.eligible_for_award = True
        offer.normalized_unit_rate = Decimal("2")
        offer.estimated_line_amount = line.requested_quantity * Decimal("2") if line.requested_quantity is not None else None
        offer.blockers = []; offer.excluded_terms = []
    data.lines[0].offers[0].vendor_code = "=1+1"
    with Session(app.state.engine) as session:
        snapshot = session.get(ComparisonSnapshot, snapshot_id)
        snapshot.data_json = data.model_dump_json()
        fingerprint = snapshot.fingerprint
        session.add(snapshot); session.commit()
    base = f"{API}/events/{event_id}/versions/{version_id}/comparison/{snapshot_id}/award-scenarios"
    row = client.post(base, json={"strategy": "single_supplier"}).json()
    assert row["completeness"] == "complete"
    assert row["total_cost"] is not None
    assert len(row["allocations"]) == 30
    import app.award_api as award_api
    monkeypatch.setattr(award_api, "_build", lambda *_: (data, fingerprint))
    assert client.post(base + f"/{row['id']}/approve", json={"reason": "Reviewed exact snapshot and accepted the proposed allocation."}).status_code == 200
    approved = client.get(base).json()[0]
    assert approved["approval_status"] == "approved"
    assert approved["approved_by"] == "Category Buyer"
    exported = client.get(base + f"/{row['id']}/export")
    assert exported.status_code == 200, exported.text
    records = list(csv.DictReader(StringIO(exported.text)))
    assert len(records) == 30
    assert {record["scenario_id"] for record in records} == {row["id"]}
    assert {record["comparison_snapshot_id"] for record in records} == {str(snapshot_id)}
    assert {record["snapshot_fingerprint"] for record in records} == {fingerprint}
    assert {record["approval_status"] for record in records} == {"approved"}
    assert records[0]["unit_rate"] == "2"
    assert "'=1+1" in {record["vendor_code"] for record in records}
    wrong_snapshot = client.get(f"{API}/events/{event_id}/versions/{version_id}/comparison/{UUID(int=999)}/award-scenarios/{row['id']}/export")
    assert wrong_snapshot.status_code == 404
    with Session(app.state.engine) as session:
        assert len(session.exec(select(Allocation).where(Allocation.scenario_id == UUID(row["id"]))).all()) == 30
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "award_scenario_approved")).all()) == 1


def test_warehouse_shares_persist_per_sku_and_unassessed_coverage_stays_a_blocker(setup):
    app, client, event_id, copilot, vendors = setup
    version_id = publish(client, copilot)["version"]["id"]
    with Session(app.state.engine) as session:
        version = session.get(RFxVersion, UUID(version_id))
        version.procurement_basis_json = ProcurementBasis(quantity_period="annual", contract_months=12,
            allocations=[{"location": "Gurugram", "percent": "40"},
                         {"location": "Bhiwandi", "percent": "35"},
                         {"location": "Hyderabad", "percent": "25"}]).model_dump_json()
        session.add(Invitation(version_id=UUID(version_id), vendor_id=UUID(vendors[0]["id"]), status="awaiting_response"))
        session.add(version); session.commit()
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    assert [(item["location"], Decimal(item["percent"])) for item in comparison["data"]["delivery_allocations"]] == [
        ("Gurugram", Decimal("40")), ("Bhiwandi", Decimal("35")), ("Hyderabad", Decimal("25"))]
    snapshot_id = UUID(comparison["snapshot_id"])
    data = ComparisonData.model_validate(comparison["data"])
    for supplier in data.suppliers:
        supplier.response_status = "received"; supplier.qualification_status = "pass"
    for line in data.lines:
        offer = line.offers[0]
        offer.status = "ready"; offer.qualification_status = "pass"; offer.eligible_for_award = True
        offer.normalized_unit_rate = Decimal("2")
        offer.estimated_line_amount = line.requested_quantity * Decimal("2") if line.requested_quantity is not None else None
        offer.blockers = []; offer.excluded_terms = []
    with Session(app.state.engine) as session:
        snapshot = session.get(ComparisonSnapshot, snapshot_id)
        snapshot.data_json = data.model_dump_json()
        fingerprint = snapshot.fingerprint
        session.add(snapshot); session.commit()
    url = f"{API}/events/{event_id}/versions/{version_id}/comparison/{snapshot_id}/award-scenarios"
    created = client.post(url, json={"strategy": "single_supplier"})
    assert created.status_code == 200, created.text
    scenario = created.json()
    assert scenario["completeness"] == "partial"
    assert scenario["total_cost"] is None
    assert any("supplier coverage at each location is not fully buyer-confirmed" in item for item in scenario["blockers"])
    first = scenario["allocations"][0]
    assert len(first["site_quantities"]) == 3
    assert sum((Decimal(row["quantity"]) for row in first["site_quantities"]), Decimal("0")) == Decimal(first["quantity"])
    assert [row["location"] for row in first["site_quantities"]] == ["Bhiwandi", "Gurugram", "Hyderabad"]
    assert {row["supplier_coverage"] for row in first["site_quantities"]} == {"not_assessed"}
    with Session(app.state.engine) as session:
        persisted = session.exec(select(AllocationSiteQuantity)).all()
        assert len(persisted) == 90
        assert {row.supplier_coverage_status for row in persisted} == {"not_assessed"}


def test_geographic_award_api_persists_per_sku_supplier_and_location(setup):
    app, client, event_id, copilot, vendors = setup
    version_id = publish(client, copilot)["version"]["id"]
    with Session(app.state.engine) as session:
        version = session.get(RFxVersion, UUID(version_id))
        version.procurement_basis_json = ProcurementBasis(quantity_period="annual", contract_months=12,
            allocations=[{"location": "Gurugram", "percent": "40"},
                         {"location": "Bhiwandi", "percent": "35"},
                         {"location": "Hyderabad", "percent": "25"}]).model_dump_json()
        session.add(Invitation(version_id=UUID(version_id), vendor_id=UUID(vendors[0]["id"]), status="awaiting_response"))
        session.add(version); session.commit()
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    snapshot_id = UUID(comparison["snapshot_id"])
    data = ComparisonData.model_validate(comparison["data"])
    supplier = data.suppliers[0]
    supplier.response_status = "received"; supplier.qualification_status = "pass"
    supplier.delivery_coverage = [SupplierDeliveryCoverage(location=name, outcome="covered",
        decision_id=UUID(int=index + 10), source_run_id=UUID(int=20), raw_source_value=f"Confirmed {name}",
        reason="Buyer checked supplier response.") for index, name in enumerate(("Gurugram", "Bhiwandi", "Hyderabad"))]
    for line in data.lines:
        offer = line.offers[0]
        offer.status = "ready"; offer.qualification_status = "pass"; offer.eligible_for_award = True
        offer.normalized_unit_rate = Decimal("2")
        offer.estimated_line_amount = line.requested_quantity * Decimal("2") if line.requested_quantity is not None else None
        offer.blockers = []; offer.excluded_terms = []
    with Session(app.state.engine) as session:
        snapshot = session.get(ComparisonSnapshot, snapshot_id)
        snapshot.data_json = data.model_dump_json()
        fingerprint = snapshot.fingerprint
        session.add(snapshot); session.commit()
    base = f"{API}/events/{event_id}/versions/{version_id}/comparison/{snapshot_id}/award-scenarios"
    created = client.post(base, json={"strategy": "lowest_eligible_per_location"})
    assert created.status_code == 200, created.text
    scenario = created.json()
    assert scenario["completeness"] == "complete"
    assert len(scenario["allocations"]) == 90
    assert {row["delivery_location"] for row in scenario["allocations"]} == {"Gurugram", "Bhiwandi", "Hyderabad"}
    assert all(len(row["site_quantities"]) == 1 and row["site_quantities"][0]["supplier_coverage"] == "covered"
               for row in scenario["allocations"])
    source_quantity = next(line.requested_quantity for line in data.lines if line.line_code == "CTN-001")
    assert sum((Decimal(row["quantity"]) for row in scenario["allocations"]
                if row["line_code"] == "CTN-001"), Decimal("0")) == source_quantity
    import app.award_api as award_api
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(award_api, "_build", lambda *_: (data, fingerprint))
    try:
        approved = client.post(base + f"/{scenario['id']}/approve", json={"reason": "Reviewed covered site splits and matching prices."})
        assert approved.status_code == 200, approved.text
    finally:
        monkeypatch.undo()
    with Session(app.state.engine) as session:
        persisted = session.exec(select(Allocation).where(Allocation.scenario_id == UUID(scenario["id"]))).all()
        sites = session.exec(select(AllocationSiteQuantity).where(
            AllocationSiteQuantity.allocation_id.in_([row.id for row in persisted]))).all()
        assert len(persisted) == len(sites) == 90
