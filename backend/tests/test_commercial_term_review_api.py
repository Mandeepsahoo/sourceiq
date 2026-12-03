import json
from decimal import Decimal
from uuid import UUID

import pytest
from sqlmodel import Session, select

from app.extraction_schema import CommercialTerms, DocumentExtraction, Fact
from app.models import (AuditEvent, ExtractionSourceRun, QuoteNormalizationSnapshot,
                        QuoteLineFreightApplication, QuoteTermNormalizationApplication, QuoteTermReviewDecision)
from test_distribution import API, setup as distribution_setup
from test_sku_mapping_api import prepared_source


@pytest.fixture
def setup(tmp_path):
    yield from distribution_setup.__wrapped__(tmp_path)


def source_with_terms(setup):
    app, client, event_id, response_id, run_id, _ = prepared_source(setup)
    with Session(app.state.engine) as session:
        source = session.get(ExtractionSourceRun, run_id)
        extraction = DocumentExtraction.model_validate_json(source.extraction_json)
        extraction.commercial_terms = CommercialTerms.model_validate({**{name: None for name in CommercialTerms.model_fields},
            "payment": Fact(status="stated", raw_value="Net 45 days", citations=[]),
            "freight_status": Fact(status="conflicting", raw_value=None, citations=[])})
        source.extraction_json = extraction.model_dump_json()
        source.evidence_json = json.dumps([{"field_path": "commercial_terms.payment", "validation_status": "checked"},
            {"field_path": "commercial_terms.freight_status", "validation_status": "invalid"}])
        session.add(source); session.commit()
    return app, client, event_id, response_id, run_id


def source_with_line_discount(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = prepared_source(setup)
    with Session(app.state.engine) as session:
        source = session.get(ExtractionSourceRun, run_id)
        extraction = DocumentExtraction.model_validate_json(source.extraction_json)
        extraction.lines[0] = extraction.lines[0].model_copy(update={
            "item_discount": Fact(status="stated", raw_value="5%", citations=[]),
            "conditions": Fact(status="not_stated", raw_value=None, citations=[]),
        })
        source.extraction_json = extraction.model_dump_json()
        evidence = json.loads(source.evidence_json)
        evidence.append({"field_path": "lines.0.item_discount", "validation_status": "checked"})
        source.evidence_json = json.dumps(evidence)
        session.add(source)
        session.commit()
    return app, client, event_id, response_id, run_id, buyer_line_id


def source_with_line_moq(setup):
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
    return app, client, event_id, response_id, run_id, buyer_line_id


def source_with_line_freight(setup, wording="INR 2/carton"):
    app, client, event_id, response_id, run_id, buyer_line_id = prepared_source(setup)
    with Session(app.state.engine) as session:
        source = session.get(ExtractionSourceRun, run_id)
        extraction = DocumentExtraction.model_validate_json(source.extraction_json)
        extraction.lines[0] = extraction.lines[0].model_copy(update={
            "freight": Fact(status="stated", raw_value=wording, citations=[]),
        })
        source.extraction_json = extraction.model_dump_json()
        evidence = json.loads(source.evidence_json)
        evidence.append({"field_path": "lines.0.freight", "validation_status": "checked"})
        source.evidence_json = json.dumps(evidence)
        session.add(source); session.commit()
    return app, client, event_id, response_id, run_id, buyer_line_id


def test_commercial_term_review_requires_checked_evidence_and_records_append_only_history(setup):
    app, client, event_id, response_id, run_id = source_with_terms(setup)
    base = f"{API}/events/{event_id}/responses/{response_id}/commercial-terms/{run_id}"
    initial = client.get(base)
    assert initial.status_code == 200, initial.text
    terms = {row["field_path"]: row for row in initial.json()["terms"]}
    assert terms["commercial_terms.payment"]["raw_value"] == "Net 45 days"
    assert terms["commercial_terms.payment"]["evidence_status"] == "checked"
    assert terms["commercial_terms.freight_status"]["evidence_status"] == "review_required"
    blocked = client.post(base + "/decisions", json={"field_path": "commercial_terms.freight_status", "action": "accept",
        "scope": "quotation", "applicability": "Applies to all deliveries", "reason": "Evidence does not validate."})
    assert blocked.status_code == 409
    accepted = client.post(base + "/decisions", json={"field_path": "commercial_terms.payment", "action": "accept",
        "scope": "quotation", "applicability": "Applies to all invoices under this quotation.", "reason": "Supplier stated this in the checked quotation."})
    assert accepted.status_code == 200, accepted.text
    again = client.post(base + "/decisions", json={"field_path": "commercial_terms.payment", "action": "defer",
        "scope": "unknown", "reason": "Buyer requested confirmation from supplier."})
    assert again.status_code == 200
    payment = next(row for row in client.get(base).json()["terms"] if row["field_path"] == "commercial_terms.payment")
    assert payment["action"] == "defer"
    with Session(app.state.engine) as session:
        history = session.exec(select(QuoteTermReviewDecision).where(QuoteTermReviewDecision.field_path == "commercial_terms.payment")).all()
        assert [row.action for row in history] == ["accept", "defer"]
        audits = session.exec(select(AuditEvent).where(AuditEvent.entity_type == "commercial_term_decision")).all()
        assert len(audits) == 2


def test_acceptance_requires_explicit_scope_and_applicability(setup):
    _, client, event_id, response_id, run_id = source_with_terms(setup)
    url = f"{API}/events/{event_id}/responses/{response_id}/commercial-terms/{run_id}/decisions"
    response = client.post(url, json={"field_path": "commercial_terms.payment", "action": "accept",
        "scope": "unknown", "applicability": "", "reason": "Need more supplier context."})
    assert response.status_code == 422


def test_accepted_line_discount_is_applied_to_a_new_normalization_snapshot_and_can_be_deferred(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = source_with_line_discount(setup)
    mapping_url = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    assert client.post(mapping_url).status_code == 200
    confirmed = client.post(mapping_url + "/0/decision", json={"action": "confirm", "rfx_line_id": str(buyer_line_id),
        "reason": "Checked the item code and carton specification."})
    assert confirmed.status_code == 200, confirmed.text
    normalization_url = f"{API}/events/{event_id}/responses/{response_id}/normalizations/{run_id}"
    before = client.post(normalization_url, json={}).json()["items"][0]
    assert before["result"]["normalized_unit_rate"] == "10"
    assert before["result"]["line_discount_percent_applied"] is None
    assert any("Discounts are excluded" in text for text in before["result"]["excluded_terms"])

    terms_url = f"{API}/events/{event_id}/responses/{response_id}/commercial-terms/{run_id}"
    accepted = client.post(terms_url + "/decisions", json={
        "field_path": "lines.0.item_discount", "action": "accept", "scope": "line",
        "applicability": "Applies to this quoted item and all units in its line price.",
        "reason": "Source states an unconditional five percent line discount.",
        "application": {"operation": "line_percentage_discount", "rate_percent": "5"},
    })
    assert accepted.status_code == 200, accepted.text
    term = next(row for row in accepted.json()["terms"] if row["field_path"] == "lines.0.item_discount")
    assert term["application"]["operation"] == "line_percentage_discount"
    assert Decimal(term["application"]["rate_percent"]) == Decimal("5")

    after = client.post(normalization_url, json={}).json()["items"][0]
    assert after["snapshot_id"] != before["snapshot_id"]
    assert after["applied_term_decision_id"] == term["id"]
    assert Decimal(after["result"]["gross_normalized_unit_rate"]) == Decimal("10")
    assert Decimal(after["result"]["line_discount_amount_per_unit"]) == Decimal("0.5")
    assert Decimal(after["result"]["normalized_unit_rate"]) == Decimal("9.5")
    assert not any("Discounts are excluded" in text for text in after["result"]["excluded_terms"])
    with Session(app.state.engine) as session:
        snapshot = session.get(QuoteNormalizationSnapshot, UUID(after["snapshot_id"]))
        saved_inputs = json.loads(snapshot.source_values_json)
        assert saved_inputs["discount_review_decision_id"] == term["id"]
        assert session.exec(select(QuoteTermNormalizationApplication)).all()

    deferred = client.post(terms_url + "/decisions", json={"field_path": "lines.0.item_discount", "action": "defer",
        "scope": "unknown", "reason": "Supplier must confirm discount applicability."})
    assert deferred.status_code == 200
    after_defer = client.post(normalization_url, json={}).json()["items"][0]
    assert after_defer["snapshot_id"] != after["snapshot_id"]
    assert after_defer["result"]["normalized_unit_rate"] == "10"
    assert after_defer["applied_term_decision_id"] is None
    with Session(app.state.engine) as session:
        deferred_row = session.exec(select(QuoteTermReviewDecision).where(
            QuoteTermReviewDecision.field_path == "lines.0.item_discount"
        ).order_by(QuoteTermReviewDecision.created_at.desc(), QuoteTermReviewDecision.id.desc())).first()
        deferred_snapshot = session.get(QuoteNormalizationSnapshot, UUID(after_defer["snapshot_id"]))
        assert json.loads(deferred_snapshot.source_values_json)["discount_review_decision_id"] == str(deferred_row.id)


def test_exact_line_freight_is_source_checked_and_persisted_in_normalization(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = source_with_line_freight(setup)
    mapping_url = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    assert client.post(mapping_url).status_code == 200
    assert client.post(mapping_url + "/0/decision", json={"action": "confirm", "rfx_line_id": str(buyer_line_id),
        "reason": "Checked the item code and carton unit."}).status_code == 200
    normalization_url = f"{API}/events/{event_id}/responses/{response_id}/normalizations/{run_id}"
    before = client.post(normalization_url, json={}).json()["items"][0]
    assert any("Freight is excluded" in item for item in before["result"]["excluded_terms"])
    terms_url = f"{API}/events/{event_id}/responses/{response_id}/commercial-terms/{run_id}/decisions"
    accepted = client.post(terms_url, json={"field_path": "lines.0.freight", "action": "accept", "scope": "line",
        "applicability": "Applies to each carton quoted on this line.", "reason": "Checked the exact freight basis.",
        "application": {"operation": "line_freight_per_unit", "amount": "2", "currency": "INR", "uom": "finished_carton"}})
    assert accepted.status_code == 200, accepted.text
    after = client.post(normalization_url, json={}).json()["items"][0]
    assert after["snapshot_id"] != before["snapshot_id"]
    assert Decimal(after["result"]["normalized_unit_rate"]) == Decimal("10")
    assert Decimal(after["result"]["freight_normalized_amount_per_unit"]) == Decimal("2")
    assert Decimal(after["result"]["pre_tax_landed_unit_rate"]) == Decimal("12")
    assert not any("Freight is excluded" in item for item in after["result"]["excluded_terms"])
    with Session(app.state.engine) as session:
        application = session.exec(select(QuoteLineFreightApplication)).one()
        assert application.amount == Decimal("2") and application.currency == "INR"


def test_lump_sum_freight_cannot_be_applied_as_per_unit(setup):
    _, client, event_id, response_id, run_id, _ = source_with_line_freight(setup, "INR 1,000 fixed freight per quotation")
    url = f"{API}/events/{event_id}/responses/{response_id}/commercial-terms/{run_id}/decisions"
    response = client.post(url, json={"field_path": "lines.0.freight", "action": "accept", "scope": "line",
        "applicability": "Fixed once for the supplier quote only.", "reason": "Recording for review.",
        "application": {"operation": "line_freight_per_unit", "amount": "1000", "currency": "INR", "uom": "finished_carton"}})
    assert response.status_code == 422


def test_percentage_discount_application_must_match_unconditional_source_fact(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = source_with_line_discount(setup)
    url = f"{API}/events/{event_id}/responses/{response_id}/commercial-terms/{run_id}/decisions"
    body = {"field_path": "lines.0.item_discount", "action": "accept", "scope": "line",
        "applicability": "Applies to every unit on this line.", "reason": "Reviewing the source amount.",
        "application": {"operation": "line_percentage_discount", "rate_percent": "6"}}
    mismatch = client.post(url, json=body)
    assert mismatch.status_code == 422
    with Session(app.state.engine) as session:
        source = session.exec(select(ExtractionSourceRun).where(ExtractionSourceRun.run_id == run_id)).one()
        extraction = DocumentExtraction.model_validate_json(source.extraction_json)
        extraction.lines[0] = extraction.lines[0].model_copy(update={
            "conditions": Fact(status="stated", raw_value="Only applies above 1,000 units", citations=[])
        })
        source.extraction_json = extraction.model_dump_json()
        session.add(source)
        session.commit()
    conditional = client.post(url, json={**body, "application": {"operation": "line_percentage_discount", "rate_percent": "5"}})
    assert conditional.status_code == 422


def test_moq_application_requires_confirmed_mapping_matching_unit_and_checked_source(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = source_with_line_moq(setup)
    base = f"{API}/events/{event_id}/responses/{response_id}"
    decision_url = f"{base}/commercial-terms/{run_id}/decisions"
    body = {"field_path": "lines.0.minimum_order_quantity", "action": "accept", "scope": "line",
        "applicability": "Applies to this supplier SKU offer.", "reason": "Buyer reviewed the quoted MOQ evidence.",
        "application": {"operation": "line_minimum_order_quantity", "quantity": "50", "uom": "finished_carton"}}
    assert client.post(decision_url, json=body).status_code == 422
    mapping_url = f"{base}/sku-mappings/{run_id}"
    assert client.post(mapping_url).status_code == 200
    assert client.post(mapping_url + "/0/decision", json={"action": "confirm", "rfx_line_id": str(buyer_line_id),
        "reason": "Verified buyer and supplier SKU and unit."}).status_code == 200
    wrong_unit = {**body, "application": {**body["application"], "uom": "piece"}}
    assert client.post(decision_url, json=wrong_unit).status_code == 422
    accepted = client.post(decision_url, json=body)
    assert accepted.status_code == 200, accepted.text
    term = next(row for row in accepted.json()["terms"] if row["field_path"] == "lines.0.minimum_order_quantity")
    assert term["application"]["operation"] == "line_minimum_order_quantity"
    assert Decimal(term["application"]["quantity"]) == Decimal("50")
    assert term["application"]["uom"] == "finished_carton"
    deferred = client.post(decision_url, json={"field_path": "lines.0.minimum_order_quantity", "action": "defer",
        "scope": "unknown", "reason": "Supplier needs to confirm this minimum."})
    assert deferred.status_code == 200
    term = next(row for row in deferred.json()["terms"] if row["field_path"] == "lines.0.minimum_order_quantity")
    assert term["action"] == "defer" and term["application"] is None
