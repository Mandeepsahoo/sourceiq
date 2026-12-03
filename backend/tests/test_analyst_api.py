from uuid import UUID, uuid4
from types import SimpleNamespace

import pytest
from sqlmodel import Session, select

from app.analyst_api import _execute_tool
from app.comparison import ComparisonData
from app.models import AnalystConversation, AnalystMessage, AnalysisRun, AuditEvent, Invitation
from test_distribution import API, publish, setup as distribution_setup


@pytest.fixture
def setup(tmp_path):
    yield from distribution_setup.__wrapped__(tmp_path)


def test_analyst_conversation_is_pinned_to_comparison_and_persists(setup):
    app, client, event_id, copilot, vendors = setup
    version_id = publish(client, copilot)["version"]["id"]
    with Session(app.state.engine) as session:
        session.add(Invitation(version_id=UUID(version_id), vendor_id=UUID(vendors[0]["id"]), status="awaiting_response"))
        session.commit()
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    base = f"{API}/events/{event_id}/versions/{version_id}/analyst/conversations"
    created = client.post(base, json={"comparison_snapshot_id": comparison["snapshot_id"]})
    assert created.status_code == 200, created.text
    conversation = created.json()
    assert conversation["comparison_snapshot_id"] == comparison["snapshot_id"]
    listed = client.get(base, params={"comparison_snapshot_id": comparison["snapshot_id"]})
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == conversation["id"]
    assert client.get(base + f"/{conversation['id']}").json()["messages"] == []
    assert client.get(f"{API}/events/{event_id}/versions/{uuid4()}/analyst/conversations/{conversation['id']}").status_code == 404
    assert client.get(f"{API}/events/{uuid4()}/versions/{version_id}/analyst/conversations/{conversation['id']}").status_code == 404
    assert client.post(base, json={"comparison_snapshot_id": str(uuid4())}).status_code == 404
    assert client.post(base + f"/{conversation['id']}/messages", json={"question": "  "}).status_code == 422
    with Session(app.state.engine) as session:
        assert len(session.exec(select(AnalystConversation)).all()) == 1
        assert len(session.exec(select(AnalystMessage)).all()) == 0
        assert len(session.exec(select(AnalysisRun)).all()) == 0
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "analyst_conversation_created")).all()) == 1


def test_allowlisted_analyst_tool_uses_deterministic_snapshot_data(setup):
    app, client, event_id, copilot, vendors = setup
    version_id = publish(client, copilot)["version"]["id"]
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    data = ComparisonData.model_validate(comparison["data"])
    result = _execute_tool("overall_comparison", "{}", data)
    assert result["line_count"] == len(data.lines)
    assert result["supplier_count"] == len(data.suppliers)
    with pytest.raises(Exception):
        _execute_tool("unrestricted_sql", "{}", data)
    with pytest.raises(Exception):
        _execute_tool("line_comparison", '{"line_code":"CTN-001","extra":"x"}', data)


def test_responses_api_call_contract_uses_one_allowlisted_tool_and_structured_answer(monkeypatch):
    import app.analyst_api as analyst_api

    class FakeResponses:
        def __init__(self): self.calls = []
        def create(self, **kwargs):
            self.calls.append(kwargs)
            if len(self.calls) == 1:
                return SimpleNamespace(output=[SimpleNamespace(type="function_call", name="overall_comparison", arguments="{}")], usage=None)
            return SimpleNamespace(output_text='{"message":"The comparison has no supplier responses."}', usage=None)

    fake_responses = FakeResponses()
    class FakeClient:
        def __init__(self, **_kwargs): self.responses = fake_responses
    monkeypatch.setattr(analyst_api, "OpenAI", FakeClient)
    from pydantic import SecretStr
    from types import SimpleNamespace as NS
    settings = NS(openai_api_key=SecretStr("test-only"), openai_model="test-model")
    data = ComparisonData(event_id=uuid4(), version_id=uuid4(), rfx_title="RFQ", base_currency="INR",
        suppliers=[], lines=[], source_run_ids=[], normalization_snapshot_ids=[], qualification_snapshot_ids=[])
    answer, tool, args, result, usage = analyst_api._respond(settings, "Summarize coverage", [], data)
    assert answer == "The comparison has no supplier responses."
    assert tool == "overall_comparison" and args == "{}"
    assert result["supplier_count"] == 0
    assert usage is None
    assert len(fake_responses.calls) == 2
    assert fake_responses.calls[0]["store"] is False
    assert fake_responses.calls[0]["tools"] == analyst_api.TOOLS
    assert fake_responses.calls[1]["text"]["format"]["type"] == "json_schema"


def test_missing_openai_configuration_returns_retryable_saved_failure(setup):
    app, client, event_id, copilot, _ = setup
    version_id = publish(client, copilot)["version"]["id"]
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    base = f"{API}/events/{event_id}/versions/{version_id}/analyst/conversations"
    conversation = client.post(base, json={"comparison_snapshot_id": comparison["snapshot_id"]}).json()
    response = client.post(base + f"/{conversation['id']}/messages", json={"question": "Summarize supplier coverage"})
    assert response.status_code == 503
    assert "server-side OpenAI" in response.json()["error"]["message"]
    persisted = client.get(base + f"/{conversation['id']}").json()
    assert len(persisted["messages"]) == 1
    assert persisted["messages"][0]["status"] == "failed"
    assert persisted["messages"][0]["content"] == "Summarize supplier coverage"
    with Session(app.state.engine) as session:
        run = session.exec(select(AnalysisRun)).first()
        assert run is not None and run.status == "failed"


def test_large_analyst_tool_lineage_is_persisted_without_truncation(setup, monkeypatch):
    import app.analyst_api as analyst_api

    app, client, event_id, copilot, _ = setup
    version_id = publish(client, copilot)["version"]["id"]
    comparison = client.post(f"{API}/events/{event_id}/versions/{version_id}/comparison").json()
    base = f"{API}/events/{event_id}/versions/{version_id}/analyst/conversations"
    conversation = client.post(base, json={"comparison_snapshot_id": comparison["snapshot_id"]}).json()
    source_result = {"large_evidence": "x" * 15_000}
    monkeypatch.setattr(analyst_api, "_respond", lambda *_: (
        "Summary from the deterministic data.", "overall_comparison", "{}", source_result, None
    ))

    asked = client.post(f"{base}/{conversation['id']}/messages", json={"question": "Summarize the comparison"})
    assert asked.status_code == 200, asked.text
    submitted_lineage = asked.json()["message"]["tool_result"]
    reopened_lineage = client.get(f"{base}/{conversation['id']}").json()["messages"][-1]["tool_result"]
    listed_lineage = client.get(base, params={"comparison_snapshot_id": comparison["snapshot_id"]}).json()[0]["messages"][-1]["tool_result"]
    assert submitted_lineage == reopened_lineage == listed_lineage
    assert len(reopened_lineage["result"]["large_evidence"]) == 15_000
    assert reopened_lineage["tool"] == "overall_comparison"

    with Session(app.state.engine) as session:
        run = session.exec(select(AnalysisRun)).one()
        assert len(run.tool_results_json) > 10_000
