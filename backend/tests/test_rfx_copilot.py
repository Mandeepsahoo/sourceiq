import json
import sqlite3
from contextlib import closing
from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx import Request, Response
from openai import APIConnectionError, RateLimitError
from sqlmodel import Session, select

from app.config import Settings
from app.database import create_database_engine, initialize_database
from app.main import create_app
from app.models import (
    QuestionnaireQuestion,
    RFxBuyerTurn,
    RFxConversationMessage,
    RFxLine,
    RFxVersion,
    SourcingEvent,
)


def make_client(tmp_path, monkeypatch=None):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'copilot.db'}",
        cors_origins=["http://localhost:5173"],
        openai_api_key="test-key",
        openai_model="test-model",
    )
    app = create_app(settings)
    if monkeypatch is not None:
        fake_openai = FakeOpenAI()
        app.state.fake_openai = fake_openai
        monkeypatch.setattr("app.rfx_copilot.OpenAI", lambda **_: fake_openai)
    return app, TestClient(app)


class FakeOpenAI:
    def __init__(self):
        self.responses = self
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            arguments = {
                "title": None,
                "objective": None,
                "delivery_location": None,
                "delivery_date": None,
                "response_deadline": None,
                "base_currency": None,
                "commercial_terms": None,
                "line_items": [
                    {
                        "line_code": "CTN-NEW",
                        "description": "Recycled kraft carton",
                        "specifications": "300 x 200 x 150 mm",
                        "requested_quantity": "12,000",
                        "requested_uom": "finished_carton",
                        "delivery_requirement": "Pune hub",
                    }
                ],
                "questionnaire": None,
            }
            return SimpleNamespace(
                output=[
                    SimpleNamespace(
                        type="function_call",
                        name="update_rfx_draft",
                        arguments=json.dumps(arguments),
                        call_id="call-1",
                    )
                ],
                output_text="",
            )
        return SimpleNamespace(
            output=[],
            output_text=json.dumps(
                {
                    "message": "I added the requested line item to the RFx draft.",
                    "clarifying_questions": [],
                    "assumptions": [],
                }
            ),
        )


def create_draft(client):
    response = client.post("/api/rfx/conversations")
    assert response.status_code == 201
    return response.json()


def tool_response(arguments):
    return SimpleNamespace(
        output=[SimpleNamespace(
            type="function_call", name="update_rfx_draft", call_id="draft-1",
            arguments=json.dumps(arguments),
        )],
        output_text="",
    )


def reply_response(message="Draft reviewed."):
    return SimpleNamespace(output=[], output_text=json.dumps({
        "message": message, "clarifying_questions": [], "assumptions": [],
    }))


def correction_response(patch, delivery_schedule_in_terms=False):
    return SimpleNamespace(output=[], output_text=json.dumps({
        "patch": patch, "delivery_schedule_in_terms": delivery_schedule_in_terms,
    }))


def use_scripted_responses(monkeypatch, *responses):
    calls = []
    response_iter = iter(responses)

    def create(**kwargs):
        calls.append(kwargs)
        response = next(response_iter)
        if isinstance(response, Exception):
            raise response
        return response

    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    monkeypatch.setattr("app.rfx_copilot.OpenAI", lambda **_: client)
    return calls


def test_recovers_contract_schedule_misfiled_as_a_delivery_date(tmp_path, monkeypatch):
    _, client = make_client(tmp_path)
    calls = use_scripted_responses(
        monkeypatch,
        tool_response({
            "title": "Corrugated packaging RFQ",
            "delivery_date": "12-month contract commencing on 1 January 2027; monthly deliveries within 7 calendar days of purchase order issuance",
            "response_deadline": "2026-12-10T18:00:00+05:30",
            "commercial_terms": "Net 45 days. GST and freight quoted separately.",
            "questionnaire": [{"question_code": "Q-01", "prompt": "Attach ISO 9001 certification.", "mandatory": True}],
        }),
        correction_response({
            "delivery_date": None,
            "commercial_terms": "12-month contract commencing on 1 January 2027. Deliver monthly within 7 calendar days of purchase order issuance.",
            "title": "This correction must not replace the valid title",
        }, delivery_schedule_in_terms=True),
        reply_response(),
    )
    with client:
        draft = create_draft(client)
        endpoint = f"/api/rfx/conversations/{draft['conversation_id']}"
        result = client.post(f"{endpoint}/messages", json={"message": (
            "Create a corrugated packaging RFQ. Contract commencing on 1 January 2027 for 12 months. "
            "Deliver monthly within 7 calendar days of purchase order issuance. Deadline 10 December 2026 at 6 PM IST. "
            "Net 45 days. GST and freight quoted separately. ISO 9001 mandatory. I will upload the line items later."
        )})
        assert result.status_code == 200
        persisted = client.get(endpoint).json()

    assert persisted["event"]["title"] == "Corrugated packaging RFQ"
    assert persisted["version"]["delivery_date"] is None
    assert persisted["version"]["response_deadline"] == "2026-12-10T12:30:00+00:00"
    assert "Net 45 days" in persisted["version"]["commercial_terms"]
    assert "12-month contract commencing on 1 January 2027" in persisted["version"]["commercial_terms"]
    assert "monthly within 7 calendar days" in persisted["version"]["commercial_terms"]
    assert not persisted["line_items"]
    assert persisted["questionnaire"][0]["mandatory"] is True
    assert not persisted["turn_feedback"]["rejected_changes"]
    assert persisted["retry_message_id"] is None
    assert len(calls) == 3
    assert calls[1]["text"]["format"]["name"] == "correct_rfx_patch"


def test_keeps_questionnaire_group_atomic_and_retries_only_failed_fields(tmp_path, monkeypatch):
    _, client = make_client(tmp_path)
    question = {"question_code": "Q-01", "prompt": "Attach certification.", "mandatory": True}
    outage = APIConnectionError(request=Request("POST", "https://api.openai.com/v1/responses"))
    calls = use_scripted_responses(
        monkeypatch,
        tool_response({
            "base_currency": "INR", "title": "Buyer RFQ",
            "questionnaire": [question, {**question, "question_code": "Q-02", "mandatory": "yes"}],
        }),
        outage,
        reply_response("All requested fields were saved."),
        tool_response({"questionnaire": [question], "title": "Unrelated overwrite attempt"}),
        reply_response(),
    )
    with client:
        conversation = create_draft(client)
        endpoint = f"/api/rfx/conversations/{conversation['conversation_id']}"
        initial = client.post(f"{endpoint}/messages", json={"message": "Use INR and require certification."})
        assert initial.status_code == 200
        partial = client.get(endpoint).json()
        assert partial["version"]["base_currency"] == "INR"
        assert partial["questionnaire"] == []
        issue = partial["turn_feedback"]["rejected_changes"][0]
        assert issue["field"] == "questionnaire"
        assert "questionnaire.1.mandatory" in issue["reason"]
        assert "all requested fields" not in partial["messages"][-1]["content"].lower()
        body = {"buyer_message_id": partial["retry_message_id"]}
        retried = client.post(f"{endpoint}/messages/retry", json=body)
        assert retried.status_code == 200
        saved = retried.json()
        assert saved["event"]["title"] == "Buyer RFQ"
        assert saved["questionnaire"][0]["mandatory"] is True
        assert saved["retry_message_id"] is None
        assert [message["role"] for message in saved["messages"]] == ["user", "assistant", "assistant"]
        assert client.post(f"{endpoint}/messages/retry", json=body).status_code == 409
    assert len([c for c in calls if c["text"]["format"]["name"] == "correct_rfx_patch"]) == 1


def test_correction_replaces_overlong_question_codes_and_retains_all_questions(tmp_path, monkeypatch):
    _, client = make_client(tmp_path)
    questions = [
        {"question_code": "ISO", "prompt": "Attach your ISO 9001 certificate.", "mandatory": True},
        {"question_code": "QUALITY_INSPECTION_PROCESS", "prompt": "Describe quality inspection."},
        {"question_code": "EMERGENCY_ORDER_CAPABILITY", "prompt": "Can you fulfill emergency orders?"},
    ]
    corrected = [questions[0], {**questions[1], "question_code": "Q-002"}, {**questions[2], "question_code": "Q-003"}]
    calls = use_scripted_responses(
        monkeypatch, tool_response({"questionnaire": questions}),
        correction_response({"questionnaire": corrected}), reply_response(),
    )
    with client:
        conversation = create_draft(client)
        endpoint = f"/api/rfx/conversations/{conversation['conversation_id']}"
        result = client.post(f"{endpoint}/messages", json={"message": "Ask these three supplier questions."})
        assert result.status_code == 200
        assert [item["question_code"] for item in result.json()["questionnaire"]] == ["ISO", "Q-002", "Q-003"]
        assert not result.json()["turn_feedback"]["rejected_changes"]
    correction_input = calls[1]["input"][-1]["content"]
    assert "questionnaire.1.question_code" in correction_input
    assert "questionnaire.2.question_code" in correction_input


def test_retries_a_saved_buyer_message_after_initial_provider_failure(tmp_path, monkeypatch):
    _, client = make_client(tmp_path)
    outage = APIConnectionError(request=Request("POST", "https://api.openai.com/v1/responses"))
    use_scripted_responses(monkeypatch, outage, tool_response({"title": "Recovered title"}), reply_response())
    with client:
        conversation = create_draft(client)
        endpoint = f"/api/rfx/conversations/{conversation['conversation_id']}"
        failed = client.post(f"{endpoint}/messages", json={"message": "Set title to Recovered title."})
        assert failed.status_code == 502
        assert "Retry the saved message" in failed.json()["error"]["message"]
        draft = client.get(endpoint).json()
        assert draft["event"]["title"] == ""
        retry = client.post(f"{endpoint}/messages/retry", json={"buyer_message_id": draft["retry_message_id"]})
        assert retry.status_code == 200
        assert retry.json()["event"]["title"] == "Recovered title"
        assert len(retry.json()["messages"]) == 2


def test_provider_rate_limit_returns_actionable_retryable_error(tmp_path, monkeypatch):
    _, client = make_client(tmp_path)
    request = Request("POST", "https://api.openai.com/v1/responses")
    outage = RateLimitError(
        "Rate limit exceeded", response=Response(429, request=request),
        body={"code": "insufficient_quota", "type": "insufficient_quota"},
    )
    use_scripted_responses(monkeypatch, outage)
    with client:
        conversation = create_draft(client)
        endpoint = f"/api/rfx/conversations/{conversation['conversation_id']}"
        failed = client.post(f"{endpoint}/messages", json={"message": "Create a packaging RFQ."})
        assert failed.status_code == 502
        message = failed.json()["error"]["message"]
        assert "no available API quota" in message
        assert "Restore API credits or adjust the project's billing limit" in message
        saved = client.get(endpoint).json()
        assert saved["messages"][-1]["role"] == "user"
        assert saved["retry_message_id"] == saved["messages"][-1]["id"]


def test_saves_valid_fields_when_the_final_model_reply_is_invalid(tmp_path, monkeypatch):
    _, client = make_client(tmp_path)
    use_scripted_responses(
        monkeypatch, tool_response({"title": "Valid title"}),
        SimpleNamespace(output=[], output_text=""),
    )
    with client:
        conversation = create_draft(client)
        endpoint = f"/api/rfx/conversations/{conversation['conversation_id']}"
        result = client.post(f"{endpoint}/messages", json={"message": "Set the title to Valid title."})
        assert result.status_code == 200
        assert result.json()["event"]["title"] == "Valid title"
        assert result.json()["turn_feedback"]["rejected_changes"][0]["field"] == "reply"
        assert client.get(endpoint).json()["retry_message_id"] == result.json()["messages"][0]["id"]


def test_legacy_message_history_survives_additive_feedback_migration(tmp_path):
    with closing(sqlite3.connect(tmp_path / "copilot.db")) as connection:
        connection.execute("""
            CREATE TABLE rfx_conversation_message (
                id CHAR(32) PRIMARY KEY NOT NULL,
                conversation_id CHAR(32) NOT NULL,
                role VARCHAR(16) NOT NULL,
                content VARCHAR(12000) NOT NULL,
                created_at DATETIME NOT NULL
            )
        """)
        connection.execute(
            "INSERT INTO rfx_conversation_message VALUES (?, ?, ?, ?, ?)",
            ("1" * 32, "2" * 32, "user", "Existing requirement", "2026-12-01 12:00:00"),
        )
        connection.commit()

    for _ in range(2):
        app, client = make_client(tmp_path)
        with client, Session(app.state.engine) as session:
            message = session.exec(select(RFxConversationMessage)).one()
            assert message.content == "Existing requirement"
            assert message.turn_feedback_json is None


def test_real_model_tool_call_updates_persisted_rfx_and_chat(tmp_path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    with client:
        initial = create_draft(client)
        response = client.post(
            f"/api/rfx/conversations/{initial['conversation_id']}/messages",
            json={
                "message": (
                    "Please add a recycled kraft carton, 12,000 pieces, "
                    "300 by 200 by 150 mm, delivered to the Pune hub."
                )
            },
        )

    assert response.status_code == 200
    result = response.json()
    assert result["latest_reply"]["message"] == "I added the requested line item to the RFx draft."
    assert len(result["line_items"]) == 1
    assert result["line_items"][0]["line_code"] == "CTN-NEW"
    assert result["line_items"][0]["requested_quantity"] == "12000.0000"
    assert result["pending_assumptions"]
    assert len(result["messages"]) == 2
    with Session(app.state.engine) as session:
        persisted = session.exec(select(RFxLine)).one()
        messages = session.exec(select(RFxConversationMessage)).all()
        assert persisted.description == "Recycled kraft carton"
        assert len(messages) == 2


def test_follow_up_turn_receives_persisted_conversation_context(tmp_path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    with client:
        draft = create_draft(client)
        first = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/messages",
            json={"message": "Add the buyer's new carton line."},
        )
        second = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/messages",
            json={"message": "Keep the requested unit as finished cartons."},
        )

    assert first.status_code == second.status_code == 200
    result = second.json()
    assert [message["role"] for message in result["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    model_input = app.state.fake_openai.calls[-1]["input"]
    user_turns = [
        item["content"]
        for item in model_input
        if isinstance(item, dict) and item.get("role") == "user"
    ]
    assert user_turns == [
        "Add the buyer's new carton line.",
        "Keep the requested unit as finished cartons.",
    ]


def test_ai_added_line_does_not_replace_existing_buyer_lines(tmp_path, monkeypatch):
    app, client = make_client(tmp_path)
    fake_openai = FakeOpenAI()
    app.state.fake_openai = fake_openai
    monkeypatch.setattr("app.rfx_copilot.OpenAI", lambda **_: fake_openai)
    with client:
        draft = create_draft(client)
        seeded_line = client.patch(
            f"/api/rfx/conversations/{draft['conversation_id']}/draft",
            json={
                "line_items": [
                    {
                        "line_code": "BUYER-001",
                        "description": "Original buyer line",
                        "specifications": "Buyer provided specification",
                        "requested_quantity": "10",
                        "requested_uom": "each",
                        "delivery_requirement": "Pune hub",
                    }
                ]
            },
        )
        assert seeded_line.status_code == 200
        response = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/messages",
            json={"message": "Add the additional recycled kraft carton line."},
        )

    assert response.status_code == 200
    result = response.json()
    assert {line["line_code"] for line in result["line_items"]} == {
        "BUYER-001",
        "CTN-NEW",
    }
    assert result["field_provenance"]["line_items.BUYER-001.description"]["source"] == "buyer_provided"
    with Session(app.state.engine) as session:
        assert len(session.exec(select(RFxLine)).all()) == 2


def release_gate_draft(client, **updates):
    draft = create_draft(client)
    url = f"/api/rfx/conversations/{draft['conversation_id']}"
    payload = {
        "title": "Packaging validation",
        "objective": "Source the specified cartons.",
        "delivery_location": "Pune",
        "response_deadline": "2099-12-10T18:00:00+05:30",
        "base_currency": "INR",
        "commercial_terms": "Contract duration: 12 months. Annual volume: 9,000 pieces. Net 45.",
        "line_items": [
            {"line_code": "CTN-001", "description": "Small packaging carton", "specifications": "3-ply",
             "requested_quantity": "100", "requested_uom": "pieces"},
            {"line_code": "CTN-002", "description": "Large packaging carton", "specifications": "5-ply",
             "requested_quantity": "200", "requested_uom": "pieces"},
        ],
        "questionnaire": [
            {"question_code": "Q-10", "prompt": "How many years of manufacturing experience do you have?"},
            {"question_code": "Q-11", "prompt": "Can you provide a product quality report?", "mandatory": True},
        ],
    }
    result = client.patch(f"{url}/draft", json={**payload, **updates})
    assert result.status_code == 200, result.text
    return url, result.json()


def test_scope_save_keeps_default_deadline_time_pending_until_approved(tmp_path):
    _, client = make_client(tmp_path)
    with client:
        url, _ = release_gate_draft(client, response_deadline="2099-12-10")
        changed = client.patch(f"{url}/draft", json={"title": "Edited", "response_deadline": "2099-12-10T11:30:00Z"}).json()
        assert [item["field_key"] for item in changed["pending_assumptions"]] == ["response_deadline_time"]
        assert client.post(f"{url}/publish", json={"confirm": True}).status_code == 422
        assert client.post(f"{url}/assumptions/approve", json={"field_key": "response_deadline_time"}).status_code == 200
        assert client.post(f"{url}/publish", json={"confirm": True}).status_code == 200


def test_review_and_publish_flag_past_cutoff_and_conflicting_commencement(tmp_path):
    _, client = make_client(tmp_path)
    with client:
        url, draft = release_gate_draft(client, response_deadline="2020-01-01T08:00:00Z")
        assert "The supplier response deadline must be in the future." in draft["missing_required_fields"]
        assert client.post(f"{url}/publish", json={"confirm": True}).status_code == 422
        url, draft = release_gate_draft(client, commercial_terms="Contract starts on 9 December 2099. Fixed prices.")
        assert any("Contract commencement" in issue for issue in draft["missing_required_fields"])
        assert client.post(f"{url}/publish", json={"confirm": True}).status_code == 422
        result = client.patch(f"{url}/draft", json={"commercial_terms": "Contract starts on December 11, 2099."})
        assert not result.json()["missing_required_fields"]
        assert client.post(f"{url}/publish", json={"confirm": True}).status_code == 200


def test_invalid_iso_currency_rejected_even_for_legacy_draft_at_publish(tmp_path):
    app, client = make_client(tmp_path)
    with client:
        url, initial = release_gate_draft(client, base_currency=" usd ")
        assert initial["version"]["base_currency"] == "USD"
        rejected = client.patch(f"{url}/draft", json={"base_currency": "ZZZ", "objective": "Do not save this"})
        assert rejected.status_code == 422
        assert client.get(url).json()["event"] == initial["event"]
        with Session(app.state.engine) as session:
            version = session.get(RFxVersion, UUID(initial["version"]["id"]))
            version.base_currency = "ZZZ"
            session.add(version)
            session.commit()
        result = client.post(f"{url}/publish", json={"confirm": True})
        assert result.status_code == 422
        assert "ISO 4217" in result.json()["error"]["message"]


def test_duration_edit_applies_only_authorized_duration(tmp_path, monkeypatch):
    use_scripted_responses(
        monkeypatch,
        tool_response({"commercial_terms": "18-month contract. Net 60.", "objective": "Different product"}),
        reply_response(),
    )
    _, client = make_client(tmp_path)
    with client:
        url, prior = release_gate_draft(client)
        result = client.post(f"{url}/messages", json={
            "message": "Change the contract duration from 12 to 18 months. Keep all other requirements unchanged.",
        }).json()
        assert result["version"]["commercial_terms"] == prior["version"]["commercial_terms"].replace("12 months", "18 months")
        assert result["event"] == prior["event"]
        assert result["line_items"] == prior["line_items"]
        assert result["questionnaire"] == prior["questionnaire"]


def test_deterministic_narrow_payment_and_location_edits_preserve_other_requirements(tmp_path, monkeypatch):
    calls = use_scripted_responses(
        monkeypatch, reply_response("I changed the payment terms."),
        tool_response({"commercial_terms": "Unauthorized replacement"}), reply_response(),
    )
    _, client = make_client(tmp_path)
    with client:
        url, before = release_gate_draft(
            client, delivery_location="Gurugram, Bhiwandi and Bengaluru", objective="Packaging for Bengaluru.",
        )
        payment = client.post(f"{url}/messages", json={"message":"Change payment terms from Net 45 to Net 60."}).json()
        assert payment["version"]["commercial_terms"] == before["version"]["commercial_terms"].replace("Net 45", "Net 60")
        assert payment["event"] == before["event"]
        location = client.post(f"{url}/messages", json={"message":"Replace Bengaluru with Hyderabad. Keep Gurugram and Bhiwandi unchanged."}).json()
        assert location["event"]["delivery_location"] == "Gurugram, Bhiwandi and Hyderabad"
        assert location["event"]["objective"] == "Packaging for Hyderabad."
        assert location["version"] == payment["version"]
        assert location["line_items"] == before["line_items"]
        assert location["questionnaire"] == before["questionnaire"]
        assert all(call["tool_choice"] == "none" for call in calls)


def test_deadline_only_turn_does_not_change_questionnaire(tmp_path, monkeypatch):
    use_scripted_responses(monkeypatch, tool_response({
        "questionnaire": [{"question_code":"Q-10","prompt":"Unrequested replacement"}],
    }), reply_response(), reply_response())
    _, client = make_client(tmp_path)
    with client:
        url, before = release_gate_draft(client)
        result = client.post(f"{url}/messages", json={"message":"Extend the response deadline to 15 December 2099 at 5 PM IST."}).json()
        assert result["version"]["response_deadline"] == "2099-12-15T11:30:00+00:00"
        assert result["questionnaire"] == before["questionnaire"]
        assert result["event"] == before["event"]
        assert result["latest_reply"]["message"] == "Saved the supplier response deadline."
        invalid = client.post(f"{url}/messages", json={"message": "Change the response deadline to 30 February 2099 at 5 PM IST."}).json()
        assert invalid["version"]["response_deadline"] == result["version"]["response_deadline"]
        assert "valid calendar date" in invalid["latest_reply"]["message"]


def test_unresolved_buyer_direction_and_read_only_review_cannot_apply_a_tool_proposal(tmp_path, monkeypatch):
    calls = use_scripted_responses(
        monkeypatch,
        tool_response({"objective": "Wrong resolved version"}),
        reply_response("Which quantity should be used?"),
        tool_response({"commercial_terms": "Unapproved payment terms"}),
        reply_response("The current RFx uses Net 45."),
    )
    _, client = make_client(tmp_path)
    with client:
        url, before = release_gate_draft(client)
        results = [
            client.post(f"{url}/messages", json={"message": prompt}).json()
            for prompt in (
                "There are conflicting quantities for both locations. Do not pick one; tell me what needs clarification.",
                "Summarize the current RFQ.",
            )
        ]
        for result in results:
            for field in ("event", "version", "line_items", "questionnaire", "field_provenance"):
                assert result[field] == before[field]
        assert all(call["tool_choice"] == "none" for call in calls)
        assert "publication_readiness" in calls[2]["input"][1]["content"]


def test_blocked_fields_do_not_commit_validated_model_proposals(tmp_path, monkeypatch):
    reply = SimpleNamespace(output=[], output_text=json.dumps({
        "message": "Which payment schedule should be used?", "clarifying_questions": ["Net 30 or Net 45?"],
        "assumptions": [], "blocked_fields": ["commercial_terms"],
    }))
    use_scripted_responses(monkeypatch, tool_response({"commercial_terms": "Net 30", "title": "Approved title"}), reply)
    _, client = make_client(tmp_path)
    with client:
        url, before = release_gate_draft(client)
        after = client.post(f"{url}/messages", json={"message": "Name it Approved title. Payment is undecided."}).json()
        assert after["version"]["commercial_terms"] == before["version"]["commercial_terms"]
        assert after["event"]["title"] == "Approved title"
        assert after["latest_reply"]["clarifying_questions"] == ["Net 30 or Net 45?"]


def test_adding_one_question_preserves_existing_questions_and_terms(tmp_path, monkeypatch):
    existing = {"question_code": "Q-10", "prompt": "Do you commit to fixed pricing for 12 months?", "answer_type": "yes_no"}
    new = {"question_code": "Q-11", "prompt": "Can you provide physical samples?", "answer_type": "yes_no", "mandatory": False}
    use_scripted_responses(
        monkeypatch,
        tool_response({"questionnaire": [{**existing, "prompt": "Do you commit to fixed pricing for 18 months?"}, new], "commercial_terms": "Changed terms"}),
        reply_response(),
        tool_response({"questionnaire": [{**new, "question_code": "Q-12"}, {**new, "question_code": "Q-13"}]}),
        reply_response(),
    )
    _, client = make_client(tmp_path)
    with client:
        url, before = release_gate_draft(client, questionnaire=[existing])
        prompt = {"message": "Add exactly one mandatory supplier questionnaire question requiring physical samples."}
        after = client.post(f"{url}/messages", json=prompt).json()
        assert after["questionnaire"] == [*before["questionnaire"], {**new, "mandatory": True}]
        assert after["version"]["commercial_terms"] == before["version"]["commercial_terms"]
        assert after["latest_reply"]["message"] == "Added supplier question Q-11."
        rejected = client.post(f"{url}/messages", json=prompt).json()
        assert rejected["questionnaire"] == after["questionnaire"]
        assert rejected["turn_feedback"]["rejected_changes"][0]["field"] == "questionnaire"


def test_conversational_delete_targets_one_question_and_one_line(tmp_path, monkeypatch):
    use_scripted_responses(
        monkeypatch,
        reply_response("Removed all questions."),
        tool_response({"remove_line_codes": ["CTN-002"]}), reply_response("All cartons removed."),
        reply_response("CTN-001 has been deleted."),
    )
    _, client = make_client(tmp_path)
    with client:
        url, initial = release_gate_draft(client)
        after_question = client.post(f"{url}/messages", json={"message": "Remove the manufacturing-experience question."}).json()
        assert after_question["questionnaire"] == initial["questionnaire"][1:]
        assert after_question["line_items"] == initial["line_items"]
        assert after_question["latest_reply"]["message"] == "Removed from the draft: Q-10."
        after_line = client.post(f"{url}/messages", json={"message": "Delete only CTN-002 from the draft."}).json()
        assert after_line["line_items"] == initial["line_items"][:1]
        assert after_line["questionnaire"] == after_question["questionnaire"]
        no_deletion = client.post(f"{url}/messages", json={"message": "Delete CTN-001."}).json()
        assert no_deletion["line_items"] == after_line["line_items"]
        assert no_deletion["latest_reply"]["message"].startswith("No records were removed.")


def test_similar_question_labels_require_an_exact_deletion_target(tmp_path, monkeypatch):
    use_scripted_responses(monkeypatch, tool_response({"remove_question_codes": ["Q-10"]}), reply_response())
    questions = [
        {"question_code": "Q-10", "prompt": "How many years of experience in production?"},
        {"question_code": "Q-20", "prompt": "How many years of experience in distribution?"},
    ]
    _, client = make_client(tmp_path)
    with client:
        url, before = release_gate_draft(client, questionnaire=questions)
        result = client.post(f"{url}/messages", json={"message": "Remove the existing years-of-experience question. Keep all other questions unchanged."}).json()
        assert result["questionnaire"] == before["questionnaire"]
        assert "exact saved code" in result["turn_feedback"]["rejected_changes"][0]["reason"]


def test_unrequested_or_wrong_deletion_never_changes_saved_items(tmp_path, monkeypatch):
    use_scripted_responses(
        monkeypatch, tool_response({"remove_line_codes": ["CTN-002"]}), reply_response("I deleted it."),
    )
    _, client = make_client(tmp_path)
    with client:
        url, before = release_gate_draft(client)
        result = client.post(f"{url}/messages", json={"message": "Delete only CTN-001."}).json()
        assert result["line_items"] == before["line_items"]
        assert result["turn_feedback"]["rejected_changes"][0]["field"] == "remove_line_codes"


def test_deletion_matches_exact_code_when_one_code_has_a_shared_prefix(tmp_path, monkeypatch):
    use_scripted_responses(
        monkeypatch, tool_response({"remove_line_codes": ["CTN.002"]}), reply_response(),
    )
    _, client = make_client(tmp_path)
    lines = [
        {"line_code": "CTN", "description": "Small carton"},
        {"line_code": "CTN.002", "description": "Large carton"},
    ]
    with client:
        url, before = release_gate_draft(client, line_items=lines)
        result = client.post(f"{url}/messages", json={"message": "Keep CTN; delete only CTN.002."}).json()
        assert result["line_items"] == before["line_items"][:1]


def test_known_scope_proposes_a_reviewable_title_without_fabricating_terms(tmp_path, monkeypatch):
    use_scripted_responses(monkeypatch, tool_response({"objective": "Source reusable pallets for Pune."}), reply_response())
    _, client = make_client(tmp_path)
    with client:
        url = f"/api/rfx/conversations/{create_draft(client)['conversation_id']}"
        response = client.post(f"{url}/messages", json={"message": "Help me draft an RFQ for reusable pallets in Pune."}).json()
        assert "reusable pallets" in response["event"]["title"]
        assert response["version"]["commercial_terms"] == ""
        assert not response["line_items"]
        assert any(item["field_key"] == "title" for item in response["pending_assumptions"])


def test_explicit_required_toggle_only_changes_the_named_saved_question(tmp_path, monkeypatch):
    use_scripted_responses(monkeypatch, reply_response("Every question is required now."))
    _, client = make_client(tmp_path)
    with client:
        questions = [
            {"question_code": "Q-20", "prompt": "Can you fulfil emergency orders?", "answer_type": "yes_no"},
            {"question_code": "Q-21", "prompt": "What is the purchase order lead time?", "answer_type": "numeric"},
        ]
        url, before = release_gate_draft(client, questionnaire=questions)
        after = client.post(f"{url}/messages", json={
            "message": "Make the existing emergency order capability question mandatory. Keep the other questions unchanged.",
        }).json()
        assert after["questionnaire"] == [{**before["questionnaire"][0], "mandatory": True}, before["questionnaire"][1]]
        assert after["latest_reply"]["message"] == "Question Q-20 is now mandatory."


def test_event_link_loads_same_draft_and_published_version_without_creating_records(tmp_path):
    app, client = make_client(tmp_path)
    with client:
        url, saved = release_gate_draft(client)
        event_id = saved["event"]["id"]
        endpoint = f"/api/rfx/conversations/by-event/{event_id}"
        assert client.get("/api/events").json()[0]["has_rfx"] is True
        assert client.get(endpoint).json() == client.get(url).json()
        assert client.get(f"/api/rfx/conversations/by-event/{uuid4()}").status_code == 404
        assert len(client.get("/api/events").json()) == 1
        response = client.post(f"{url}/publish", json={"confirm": True})
        assert response.status_code == 200
        published = client.get(endpoint).json()
        assert published["conversation_id"] == saved["conversation_id"]
        assert published["version"]["status"] == "published"
        with Session(app.state.engine) as session:
            row = session.get(RFxVersion, UUID(published["version"]["id"]))
            assert str(row.supersedes_version_id) == saved["version"]["id"]


def test_stale_draft_revision_preserves_newer_edit_and_allows_explicit_reload(tmp_path):
    _, client = make_client(tmp_path)
    with client:
        url, original = release_gate_draft(client)
        revision = {"If-Match": json.dumps(original["draft_revision"])}
        first = client.patch(f"{url}/draft", headers=revision, json={"title": "First editor"})
        assert first.status_code == 200
        stale = client.patch(f"{url}/draft", headers=revision, json={"title": "Stale editor"})
        assert stale.status_code == 412
        assert stale.json()["error"]["code"] == "draft_changed"
        saved = client.get(url).json()
        assert saved["event"]["title"] == "First editor"
        assert saved["draft_revision"] != original["draft_revision"]
        assert client.post(f"{url}/publish", headers=revision, json={"confirm": True}).status_code == 412
        updated = client.patch(f"{url}/draft", headers={
            "If-Match": json.dumps(saved["draft_revision"]),
        }, json={"title": "Intentional second edit"})
        assert updated.status_code == 200
        assert updated.json()["event"]["title"] == "Intentional second edit"


def test_late_worker_cannot_finish_or_mark_a_reclaimed_turn(tmp_path, monkeypatch):
    from app import rfx_copilot

    app, client = make_client(tmp_path, monkeypatch)
    original_call = rfx_copilot._call_model
    replacement_owner = rfx_copilot.claim_owner()

    def advance_lease(settings, session, conversation, *args):
        outcome = original_call(settings, session, conversation, *args)
        # Roll back the simulated provider's local changes, then replace ownership
        # before returning a late mutation from the previous attempt.
        conversation_id = conversation.id
        session.rollback()
        with Session(app.state.engine) as later:
            turn = later.exec(select(RFxBuyerTurn)).one()
            turn.processing_owner = replacement_owner
            later.add(turn)
            later.commit()
        rfx_copilot._apply_patch(
            session, conversation, rfx_copilot.DraftPatch(title="Late worker draft change"), "buyer_provided"
        )
        assert conversation.id == conversation_id
        return outcome

    monkeypatch.setattr(rfx_copilot, "_call_model", advance_lease)
    with client:
        url, before = release_gate_draft(client)
        response = client.post(f"{url}/messages", json={"message": "Add the given packaging item."})
        assert response.status_code == 409
        current = client.get(url).json()
        assert current["event"] == before["event"]
        assert current["line_items"] == before["line_items"]
        assert [message["role"] for message in current["messages"]] == ["user"]
        with Session(app.state.engine) as session:
            turn = session.exec(select(RFxBuyerTurn)).one()
            assert turn.state == "processing" and turn.processing_owner == replacement_owner


def test_legacy_buyer_turn_table_upgrades_and_accepts_quick_chat(tmp_path, monkeypatch):
    calls = use_scripted_responses(
        monkeypatch, tool_response({"objective": "Source corrugated packaging."}), reply_response(),
    )
    app, client = make_client(tmp_path)
    with client:
        draft = create_draft(client)
    conversation_id = UUID(draft["conversation_id"])
    old_message = RFxConversationMessage(conversation_id=conversation_id, role="user", content="Previous buyer message")
    with Session(app.state.engine) as session:
        session.add(old_message)
        session.commit()
        old_message_id = old_message.id
    with closing(sqlite3.connect(tmp_path / "copilot.db")) as db, db:
        db.execute("DROP TABLE rfx_buyer_turn")
        db.execute(
            "CREATE TABLE rfx_buyer_turn (message_id CHAR(32) PRIMARY KEY REFERENCES "
            "rfx_conversation_message(id), state VARCHAR(16) NOT NULL, updated_at DATETIME NOT NULL)"
        )
        db.execute("INSERT INTO rfx_buyer_turn VALUES (?, 'completed', CURRENT_TIMESTAMP)", (old_message_id.hex,))
    url = f"/api/rfx/conversations/{conversation_id}"
    prompt = "I need help drafting a corrugated packaging RFQ."
    with TestClient(app) as upgraded:
        result = upgraded.post(f"{url}/messages", json={"message": prompt})
        assert result.status_code == 200, result.text
        assert result.json()["event"]["objective"] == "Source corrugated packaging."
    with TestClient(app) as reopened:
        messages = reopened.get(url).json()["messages"]
        assert [message["content"] for message in messages if message["role"] == "user"] == ["Previous buyer message", prompt]
        with Session(app.state.engine) as session:
            older_turn = session.get(RFxBuyerTurn, old_message_id)
            assert older_turn.state == "completed"
            assert older_turn.attachment_id is None
    assert len(calls) == 2


def test_publish_blocks_missing_required_fields_then_creates_confirmed_snapshot(tmp_path):
    app, client = make_client(tmp_path)
    with client:
        draft = create_draft(client)
        blocked = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/publish",
            json={"confirm": True},
        )
        assert blocked.status_code == 422
        assert "at least one line item" in blocked.json()["error"]["message"]

        updated = client.patch(
            f"/api/rfx/conversations/{draft['conversation_id']}/draft",
            json={
                "title": "Annual carton RFQ",
                "objective": "Source the specified corrugated cartons.",
                "delivery_location": "Pune hub",
                "response_deadline": "2027-01-15T17:00:00+05:30",
                "commercial_terms": "INR pricing, freight included, taxes stated separately.",
                "base_currency": "INR",
                "line_items": [
                    {
                        "line_code": "CTN-001",
                        "description": "Buyer specified carton",
                        "specifications": "300 x 200 x 150 mm",
                        "requested_quantity": "12000",
                        "requested_uom": "finished_carton",
                        "delivery_requirement": "Pune hub",
                    }
                ],
                "questionnaire": [
                    {
                        "question_code": "Q-1",
                        "prompt": "Describe your quality process.",
                        "answer_type": "text",
                        "mandatory": True,
                    }
                ],
            },
        )
        assert updated.status_code == 200
        missing_confirmation = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/publish",
            json={"confirm": False},
        )
        assert missing_confirmation.status_code == 422
        published = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/publish",
            json={"confirm": True},
        )

    assert published.status_code == 200
    result = published.json()
    assert result["published_version"] == 2
    assert result["version"]["status"] == "published"
    assert result["missing_required_fields"] == []
    with Session(app.state.engine) as session:
        event = session.exec(select(SourcingEvent)).one()
        versions = session.exec(select(RFxVersion).order_by(RFxVersion.version_number)).all()
        assert event.status == "published"
        assert [(version.version_number, version.status) for version in versions] == [
            (1, "superseded"),
            (2, "published"),
        ]
        assert len(session.exec(select(RFxLine)).all()) == 2
        assert len(session.exec(select(QuestionnaireQuestion)).all()) == 2


def test_assumptions_require_buyer_approval_before_publication(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        draft = create_draft(client)
        response = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/messages",
            json={"message": "Please draft an RFQ for a corrugated carton category."},
        )
        assert response.status_code == 200
        key = response.json()["pending_assumptions"][0]["field_key"]
        client.patch(
            f"/api/rfx/conversations/{draft['conversation_id']}/draft",
            json={
                "title": "Packaging RFQ",
                "objective": "Source corrugated cartons.",
                "delivery_location": "Pune hub",
                "response_deadline": "2027-01-15T17:00:00+05:30",
                "base_currency": "INR",
                "commercial_terms": "Buyer will state applicable freight and tax terms.",
            },
        )
        blocked_publish = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/publish",
            json={"confirm": True},
        )
        assert blocked_publish.status_code == 422
        assert "proposed assumptions before publishing" in blocked_publish.json()["error"]["message"]
        approval = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/assumptions/approve",
            json={"field_key": key},
        )
    assert approval.status_code == 200
    assert all(
        item["field_key"] != key for item in approval.json()["pending_assumptions"]
    )


def test_legacy_rfx_line_table_migrates_to_allow_unknown_quantities(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'legacy-rfx.db'}"
    engine = create_database_engine(database_url)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE rfx_version (id CHAR(32) PRIMARY KEY NOT NULL)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE rfx_line ("
            "id CHAR(32) PRIMARY KEY NOT NULL, version_id CHAR(32) NOT NULL, "
            "line_code VARCHAR(32) NOT NULL, description VARCHAR(500) NOT NULL, "
            "specifications_json VARCHAR(5000) NOT NULL, "
            "requested_quantity NUMERIC(18, 4) NOT NULL, "
            "requested_uom VARCHAR(40) NOT NULL, conversion_weight_kg NUMERIC(18, 6), "
            "delivery_requirement VARCHAR(500) NOT NULL, "
            "CONSTRAINT uq_rfx_line_code UNIQUE(version_id, line_code), "
            "CONSTRAINT ck_rfx_line_positive_quantity CHECK(requested_quantity > 0), "
            "FOREIGN KEY(version_id) REFERENCES rfx_version(id))"
        )
        connection.exec_driver_sql(
            "CREATE TABLE existing_line_reference ("
            "id CHAR(32) PRIMARY KEY NOT NULL, line_id CHAR(32) NOT NULL, "
            "FOREIGN KEY(line_id) REFERENCES rfx_line(id))"
        )
        connection.exec_driver_sql(
            "INSERT INTO rfx_version (id) VALUES ('11111111111111111111111111111111')"
        )
        connection.exec_driver_sql(
            "INSERT INTO rfx_line VALUES "
            "('22222222222222222222222222222222', "
            "'11111111111111111111111111111111', 'LINE-1', 'Existing', '{}', 5, "
            "'each', NULL, '')"
        )
        connection.exec_driver_sql(
            "INSERT INTO existing_line_reference VALUES "
            "('44444444444444444444444444444444', "
            "'22222222222222222222222222222222')"
        )

    initialize_database(engine)
    with engine.begin() as connection:
        columns = {
            column[1]: column
            for column in connection.exec_driver_sql("PRAGMA table_info(rfx_line)")
        }
        assert columns["requested_quantity"][3] == 0
        connection.exec_driver_sql(
            "INSERT INTO rfx_line (id, version_id, line_code, description, "
            "specifications_json, requested_quantity, requested_uom, "
            "conversion_weight_kg, delivery_requirement) VALUES "
            "('33333333333333333333333333333333', "
            "'11111111111111111111111111111111', 'LINE-2', 'Unknown quantity', '{}', "
            "NULL, 'each', NULL, '')"
        )
        assert connection.exec_driver_sql(
            "PRAGMA foreign_key_check"
        ).fetchall() == []
        assert connection.exec_driver_sql(
            "SELECT COUNT(*) FROM existing_line_reference child "
            "JOIN rfx_line line ON line.id = child.line_id"
        ).scalar_one() == 1
        assert connection.exec_driver_sql(
            "SELECT COUNT(*) FROM rfx_line WHERE requested_quantity IS NULL"
        ).scalar_one() == 1
    engine.dispose()
