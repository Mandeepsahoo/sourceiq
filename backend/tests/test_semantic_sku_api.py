import json
from types import SimpleNamespace
from uuid import UUID

import pytest
from pydantic import SecretStr
from sqlmodel import Session, select

from app.models import AuditEvent, QuoteLineMapping
from test_distribution import API, setup as distribution_setup
from test_sku_mapping_api import prepared_source


@pytest.fixture
def setup(tmp_path):
    yield from distribution_setup.__wrapped__(tmp_path)


class FakeResponses:
    def __init__(self, content): self.content = content; self.call = None
    def create(self, **kwargs):
        self.call = kwargs
        return SimpleNamespace(output_text=json.dumps(self.content))


def test_semantic_candidate_uses_structured_live_client_contract_and_never_confirms(setup, monkeypatch):
    app, client, event_id, response_id, run_id, _ = prepared_source(setup)
    app.state.settings.openai_api_key = SecretStr("test-only")
    app.state.settings.openai_model = "test-model"
    fake_responses = FakeResponses({"suggestions": [{"line_index": 0, "candidates": [{
        "line_code": "CTN-001", "confidence": 0.93, "matching_attributes": ["dimensions_mm", "ply", "gsm"],
        "specification_conflicts": [], "rationale": "Dimensions, ply and board grade align."}]}]})
    class FakeClient:
        def __init__(self, **kwargs): self.responses = fake_responses
    import app.sku_mapping_api as api
    monkeypatch.setattr(api, "OpenAI", FakeClient)
    base = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    assert client.post(base).status_code == 200
    result = client.post(base + "/semantic")
    assert result.status_code == 200, result.text
    mapping = result.json()["mappings"][0]
    assert mapping["status"] == "needs_review"
    assert mapping["confirmed_rfx_line_id"] is None
    assert mapping["suggested_rfx_line_id"] == mapping["candidates"][0]["rfx_line_id"]
    assert "uncalibrated" in mapping["rationale"]
    assert fake_responses.call["store"] is False
    assert fake_responses.call["text"]["format"]["type"] == "json_schema"
    assert "untrusted data" in fake_responses.call["input"][0]["content"]
    with Session(app.state.engine) as session:
        saved = session.exec(select(QuoteLineMapping)).one()
        assert saved.status == "needs_review"
        assert saved.confirmed_rfx_line_id is None
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "semantic_mapping_suggested")).all()) == 1


def test_semantic_candidate_rejects_unknown_buyer_code_without_saving(setup, monkeypatch):
    app, client, event_id, response_id, run_id, _ = prepared_source(setup)
    app.state.settings.openai_api_key = SecretStr("test-only")
    app.state.settings.openai_model = "test-model"
    fake_responses = FakeResponses({"suggestions": [{"line_index": 0, "candidates": [{
        "line_code": "INVENTED-SKU", "confidence": 0.9, "matching_attributes": [],
        "specification_conflicts": [], "rationale": "Invented."}]}]})
    class FakeClient:
        def __init__(self, **kwargs): self.responses = fake_responses
    import app.sku_mapping_api as api
    monkeypatch.setattr(api, "OpenAI", FakeClient)
    base = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    client.post(base)
    rejected = client.post(base + "/semantic")
    assert rejected.status_code == 502
    with Session(app.state.engine) as session:
        row = session.exec(select(QuoteLineMapping)).one()
        assert row.status == "matched"
        assert session.exec(select(AuditEvent).where(AuditEvent.action == "semantic_mapping_suggested")).all() == []


def test_semantic_mapping_requires_server_side_model_configuration(setup):
    _, client, event_id, response_id, run_id, _ = prepared_source(setup)
    base = f"{API}/events/{event_id}/responses/{response_id}/sku-mappings/{run_id}"
    client.post(base)
    response = client.post(base + "/semantic")
    assert response.status_code == 503
    assert "server-side OpenAI" in response.json()["error"]["message"]
