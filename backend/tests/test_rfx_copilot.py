import json
from io import BytesIO
from types import SimpleNamespace

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlmodel import Session, select

from app.config import Settings
from app.database import create_database_engine, initialize_database
from app.main import create_app
from app.models import (
    QuestionnaireQuestion,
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


def test_spreadsheet_import_preserves_unknown_quantity_as_missing(tmp_path, monkeypatch):
    class ImportOpenAI:
        def __init__(self):
            self.responses = self

        def create(self, **_kwargs):
            return SimpleNamespace(
                output=[],
                output_text=json.dumps(
                    {
                        "line_items": [
                            {
                                "line_code": "IMPORT-001",
                                "description": "Kraft carton",
                                "specifications": "Outer dimensions 300 x 200 x 150 mm",
                                "requested_quantity": None,
                                "requested_uom": "finished_carton",
                                "delivery_requirement": None,
                            }
                        ],
                        "clarifying_questions": ["What annual quantity is required?"],
                    }
                ),
            )

    app, client = make_client(tmp_path)
    monkeypatch.setattr("app.rfx_copilot.OpenAI", lambda **_: ImportOpenAI())
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Item", "Dimensions"])
    sheet.append(["Kraft carton", "300 x 200 x 150 mm"])
    contents = BytesIO()
    workbook.save(contents)

    with client:
        draft = create_draft(client)
        response = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/import",
            files={
                "file": (
                    "buyer_requirements.xlsx",
                    contents.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

    assert response.status_code == 200
    result = response.json()
    assert result["line_items"][0]["requested_quantity"] is None
    assert "What annual quantity is required?" in result["import_clarifying_questions"]
    assert "IMPORT-001: positive quantity" in result["missing_required_fields"]


def test_imports_all_thirty_buyer_requirement_lines(tmp_path, monkeypatch):
    line_items = [
        {
            "line_code": f"BUYER-{index:03d}",
            "description": f"Corrugated carton requirement {index}",
            "specifications": f"Buyer specification for carton {index}",
            "requested_quantity": str(index * 1000),
            "requested_uom": "finished_carton",
            "delivery_requirement": "Pune hub",
        }
        for index in range(1, 31)
    ]

    class ThirtyLineImportOpenAI:
        def __init__(self):
            self.responses = self

        def create(self, **_kwargs):
            return SimpleNamespace(
                output=[],
                output_text=json.dumps(
                    {"line_items": line_items, "clarifying_questions": []}
                ),
            )

    app, client = make_client(tmp_path)
    monkeypatch.setattr(
        "app.rfx_copilot.OpenAI", lambda **_: ThirtyLineImportOpenAI()
    )
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Buyer line", "Description", "Annual quantity", "UOM", "Technical specification"])
    for index in range(1, 31):
        sheet.append(
            [
                f"BUYER-{index:03d}",
                f"Corrugated carton requirement {index}",
                index * 1000,
                "finished_carton",
                f"Buyer specification for carton {index}",
            ]
        )
    contents = BytesIO()
    workbook.save(contents)

    with client:
        draft = create_draft(client)
        response = client.post(
            f"/api/rfx/conversations/{draft['conversation_id']}/import",
            files={
                "file": (
                    "buyer_30_line_requirements.xlsx",
                    contents.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

    assert response.status_code == 200
    result = response.json()
    assert len(result["line_items"]) == 30
    assert result["line_items"][0]["line_code"] == "BUYER-001"
    assert result["line_items"][-1]["line_code"] == "BUYER-030"
    assert all(item["requested_quantity"] is not None for item in result["line_items"])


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
