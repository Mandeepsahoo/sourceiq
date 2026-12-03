import json
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.extraction_schema import DocumentExtraction, Fact, QuotationLine
from app.main import create_app
from app.models import (AuditEvent, ExtractionRun, ExtractionSourceRun, QuoteFieldCorrection, QuoteLineMapping,
                        QuoteLineMappingDecision, QuoteNormalizationSnapshot, RFxLine, RFxVersion, Submission)
from test_distribution import API, message, publish, record, setup
from test_extraction import blank


def prepared_source(setup):
    app, client, event_id, copilot, vendors = setup
    version_id = UUID(publish(client, copilot)["version"]["id"])
    response = record(client, f"{API}/events/{event_id}/versions/{version_id}", "Mapping quote",
        "CTN-001 300 x 200 x 180 mm 3-ply Kraft-120, INR 10 per carton.", vendors[0]["id"])
    assert response.status_code == 200, response.text
    source_message = message(client, event_id, response.json()["message_id"])
    response_id = UUID(source_message["submission_id"])
    with Session(app.state.engine) as session:
        submission = session.get(Submission, response_id)
        buyer_line = session.exec(select(RFxLine).where(RFxLine.version_id == version_id,
            RFxLine.line_code == "CTN-001")).one()
        line = QuotationLine(**{
            **blank(QuotationLine),
            "supplier_item_code": Fact(status="stated", raw_value="CTN-001", citations=[]),
            "referenced_buyer_sku": Fact(status="stated", raw_value="CTN-001", citations=[]),
            "raw_description": Fact(status="stated", raw_value="Corrugated carton", citations=[]),
            "dimensions": Fact(status="stated", raw_value="300 x 200 x 180 mm", citations=[]),
            "ply": Fact(status="stated", raw_value="3-ply", citations=[]),
            "gsm": Fact(status="stated", raw_value="120 GSM", citations=[]),
            "technical_specifications": Fact(status="stated", raw_value="Kraft-120", citations=[]),
            "quoted_price": Fact(status="stated", raw_value="10", citations=[]),
            "original_currency": Fact(status="stated", raw_value="INR", citations=[]),
            "original_pricing_unit": Fact(status="stated", raw_value="per carton", citations=[]),
            "issues": [],
        })
        extraction = DocumentExtraction(business_purposes=["commercial_quotation"], quotation_header=None,
            lines=[line], commercial_terms=None, discounts=[], questionnaire_answers=[],
            supporting_document_facts=[], issues=[])
        run = ExtractionRun(submission_id=response_id, status="extracted")
        session.add(run)
        session.flush()
        source_run = ExtractionSourceRun(run_id=run.id, submission_id=response_id, source_id=uuid4(),
            source_sha256="a" * 64, physical_format="email_body", config_sha256="b" * 64,
            schema_version="test", prompt_version="test", extraction_json=extraction.model_dump_json(),
            evidence_json=json.dumps([{"field_path": field, "validation_status": "checked"} for field in
                ("lines.0.referenced_buyer_sku", "lines.0.quoted_price", "lines.0.original_currency", "lines.0.original_pricing_unit")]))
        session.add(source_run)
        session.commit()
        return app, client, event_id, response_id, source_run.run_id, buyer_line.id


def test_mapping_suggestion_is_persisted_and_buyer_confirmation_has_history(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = prepared_source(setup)
    base = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    with TestClient(create_app(app.state.settings)) as reopened:
        proposed = reopened.post(base)
        assert proposed.status_code == 200, proposed.text
        body = proposed.json()
        assert len(body["mappings"]) == 1
        mapping = body["mappings"][0]
        assert mapping["status"] == "matched"
        assert mapping["suggested_rfx_line_id"] == str(buyer_line_id)
        assert len(body["not_quoted_line_codes"]) == 29

        decision = reopened.post(base + "/0/decision", json={"action": "confirm",
            "rfx_line_id": str(buyer_line_id), "reason": "Checked source code and carton specification."})
        assert decision.status_code == 200, decision.text
        assert decision.json()["status"] == "buyer_confirmed"
        refreshed = reopened.get(base)
        assert refreshed.status_code == 200
        assert refreshed.json()["mappings"][0]["status"] == "buyer_confirmed"
        assert refreshed.json()["mappings"][0]["history"][0]["action"] == "confirm"
        assert reopened.get(f"{API}/events/{uuid4()}/responses/{response_id}/sku-mappings/{run_id}").status_code == 404

    with Session(app.state.engine) as session:
        mappings = session.exec(select(QuoteLineMapping)).all()
        decisions = session.exec(select(QuoteLineMappingDecision)).all()
        audits = session.exec(select(AuditEvent).where(AuditEvent.action == "buyer_mapping_confirm")).all()
        assert len(mappings) == len(decisions) == len(audits) == 1
        assert mappings[0].confirmed_rfx_line_id == buyer_line_id


def test_reject_requires_reason_and_does_not_leave_accepted_line(setup):
    app, client, event_id, response_id, run_id, _ = prepared_source(setup)
    base = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    proposed = client.post(base)
    assert proposed.status_code == 200
    bad = client.post(base + "/0/decision", json={"action": "reject", "reason": "no"})
    assert bad.status_code == 422
    rejected = client.post(base + "/0/decision", json={"action": "reject", "reason": "Supplier row conflicts with the required board."})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "buyer_rejected"
    assert rejected.json()["confirmed_rfx_line_id"] is None


def test_normalization_requires_buyer_mapping_and_persists_idempotent_snapshot(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = prepared_source(setup)
    mapping_url = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    norm_url = f"{API}/events/{event_id}/responses/{response_id}/normalizations/{run_id}"
    assert client.post(mapping_url).status_code == 200
    blocked = client.post(norm_url, json={})
    assert blocked.status_code == 200, blocked.text
    assert blocked.json()["items"][0]["result"]["state"] == "blocked"
    assert blocked.json()["items"][0]["result"]["normalized_unit_rate"] is None
    confirmed = client.post(mapping_url + "/0/decision", json={"action": "confirm",
        "rfx_line_id": str(buyer_line_id), "reason": "Verified the SKU and required carton specifications."})
    assert confirmed.status_code == 200
    ready = client.post(norm_url, json={})
    assert ready.status_code == 200, ready.text
    item = ready.json()["items"][0]
    assert item["result"]["state"] == "ready"
    assert item["result"]["normalized_unit_rate"] == "10"
    again = client.post(norm_url, json={})
    assert again.json()["items"][0]["snapshot_id"] == item["snapshot_id"]
    with Session(app.state.engine) as session:
        snapshots = session.exec(select(QuoteNormalizationSnapshot)).all()
        assert len(snapshots) == 2
        assert {json.loads(row.result_json)["state"] for row in snapshots} == {"blocked", "ready"}


def test_buyer_correction_is_append_only_audited_and_used_by_normalization(setup):
    app, client, event_id, response_id, run_id, buyer_line_id = prepared_source(setup)
    mapping_url = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    review_url = f"{API}/events/{event_id}/responses/{response_id}/quote-review/{run_id}/corrections"
    norm_url = f"{API}/events/{event_id}/responses/{response_id}/normalizations/{run_id}"
    client.post(mapping_url)
    client.post(mapping_url + "/0/decision", json={"action": "confirm", "rfx_line_id": str(buyer_line_id),
        "reason": "Verified the buyer SKU against the source quotation."})
    first = client.post(review_url, json={"line_index": 0, "field_name": "quoted_price",
        "corrected_value": "12.50", "reason": "Corrected OCR value after manual source inspection."})
    assert first.status_code == 200, first.text
    second = client.post(review_url, json={"line_index": 0, "field_name": "quoted_price",
        "corrected_value": "13.00", "reason": "Supplier email explicitly supersedes the earlier rate."})
    assert second.status_code == 200, second.text
    assert second.json()["original_value"] == "10"
    assert second.json()["prior_corrected_value"] == "12.50"
    assert len(client.get(review_url).json()) == 2
    result = client.post(norm_url, json={}).json()["items"][0]["result"]
    assert result["state"] == "ready"
    assert result["source_amount"] == "13.00"
    assert result["normalized_unit_rate"] == "13.00"
    with Session(app.state.engine) as session:
        assert len(session.exec(select(QuoteFieldCorrection)).all()) == 2
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "buyer_quote_field_corrected")).all()) == 2
        source = session.get(ExtractionSourceRun, run_id)
        assert DocumentExtraction.model_validate_json(source.extraction_json).lines[0].quoted_price.raw_value == "10"


def test_currency_correction_validates_iso_code(setup):
    _, client, event_id, response_id, run_id, _ = prepared_source(setup)
    url = f"{API}/events/{event_id}/responses/{response_id}/quote-review/{run_id}/corrections"
    response = client.post(url, json={"line_index": 0, "field_name": "original_currency",
        "corrected_value": "dollars", "reason": "Supplier clarified the quoted currency."})
    assert response.status_code == 422

