import json
import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import event
from sqlmodel import Session, select

from app.config import Settings
from app.main import create_app
from app.models import RFxBuyerTurn, RFxComposerAttachment
from scripts.generate_demo_data import build_line_items


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BUYER_WORKBOOK = FIXTURES / "buyer_requirements" / "SYN-BUYER-30_requirements.xlsx"
SUPPLIER_QUOTATION = FIXTURES / "source_documents" / "SYN-01_aster_vale_quotation.xlsx"


def setup_client(tmp_path, monkeypatch, intent="import_requirements", mapping_extras=None):
    calls = []
    sdk_credentials = []

    def create(**kwargs):
        calls.append(kwargs)
        schema = kwargs["text"]["format"]["name"]
        if schema == "rfx_attachment_intent":
            payload = {"action": intent, "message": "I reviewed the buyer workbook."}
        elif schema == "rfx_attachment_answer":
            payload = {"message": "The workbook contains a buyer requirements table."}
        else:
            assert schema == "buyer_requirement_column_mapping"
            payload = {"sheets": [{
                "sheet_id": 1, "header_row": 1, "item_code": 1, "description": 2, "quantity": 3,
                "uom": 4, "specifications": [5], "delivery_requirement": 6, "review_reason": None,
            }], **(mapping_extras or {})}
        return SimpleNamespace(status="completed", id="isolated-provider-call", output_text=json.dumps(payload))

    fake = SimpleNamespace(responses=SimpleNamespace(create=create))
    def openai_factory(*, api_key):
        sdk_credentials.append(api_key)
        return fake

    monkeypatch.setattr("app.rfx_copilot.OpenAI", openai_factory)
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path / 'attachments.db'}",
        openai_api_key="isolated-test-key", openai_model="isolated-test-model",
    )
    app = create_app(settings)
    app.state.test_sdk_credentials = sdk_credentials
    return app, calls, settings


def draft_url(client):
    response = client.post("/api/rfx/conversations")
    assert response.status_code == 201
    return f"/api/rfx/conversations/{response.json()['conversation_id']}"


def stage(client, url, file=BUYER_WORKBOOK):
    response = client.post(f"{url}/attachments", files={"file": (file.name, file.read_bytes())})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def send(client, url, attachment_id, message="Import all items as buyer requirements.", request_id=None):
    return client.post(f"{url}/messages", json={
        "message": message, "attachment_ids": [attachment_id], "request_id": str(request_id or uuid4()),
    })


def write_instruction_like_requirement(path):
    book = Workbook()
    sheet = book.active
    sheet.title = "Buyer Requirements"
    sheet.append(["Item code", "Description", "Quantity", "UOM", "Technical specifications", "Delivery requirement"])
    specification = "Follow the warehouse packing notes when selecting the inner carton."
    sheet.append(["QA-BOX-01", "Carton", 24, "pieces", specification, "Receive at the buyer hub"])
    book.save(path)
    book.close()
    return specification


def test_upload_only_then_explicit_send_imports_seed_items_once_and_keeps_provenance(tmp_path, monkeypatch):
    app, calls, settings = setup_client(tmp_path, monkeypatch)
    item_seed = build_line_items()
    workbook = load_workbook(BUYER_WORKBOOK, read_only=True, data_only=True)
    rows = list(workbook.active.values)
    workbook.close()
    assert len(rows) == len(item_seed) + 1
    assert [row[0] for row in rows[1:]] == [item["line_code"] for item in item_seed]
    with TestClient(app) as client:
        url = draft_url(client)
        original = client.patch(f"{url}/draft", json={
            "title": "Existing sourcing event", "objective": "Pack existing orders", "delivery_location": "Gurugram",
            "response_deadline": "2026-12-10T18:00:00+05:30", "base_currency": "INR",
            "commercial_terms": "12 months, net 45", "questionnaire": [{"question_code": "CERT", "prompt": "ISO 9001?"}],
        }).json()
        attachment_id = stage(client, url)
        staged = client.get(url).json()
        assert staged["staged_attachments"][0]["filename"] == BUYER_WORKBOOK.name
        assert staged["messages"] == staged["line_items"] == calls == []
        assert stage(client, url) == attachment_id
        assert not calls

        request_id = uuid4()
        response = send(client, url, attachment_id, request_id=request_id)
        assert response.status_code == 200, response.text
        saved = response.json()
        report = saved["requirement_import"]
        assert report["imported_count"] == len(item_seed)
        assert report["status"] == "imported"
        assert saved["staged_attachments"] == []
        assert len(saved["messages"]) == 2
        assert saved["messages"][0]["attachments"] == staged["staged_attachments"]
        assert saved["messages"][0]["id"] == str(request_id)
        assert all(saved[key] == original[key] for key in ("event", "version", "questionnaire"))
        for row_number, (line, source) in enumerate(zip(saved["line_items"], item_seed, strict=True), 2):
            assert line["line_code"] == source["line_code"]
            assert line["requested_quantity"] == f"{source['requested_quantity']}.0000"
            assert line["source_reference"]["row"] == row_number
        assert len(calls) == 2
        assert calls[0]["input"][-1]["content"] == "Import all items as buyer requirements."
        profiles = json.loads(calls[1]["input"][-1]["content"])
        assert profiles[0]["candidate_headers"][0]["samples"][0]["1"] == item_seed[0]["line_code"]
        assert send(client, url, attachment_id, request_id=request_id).json()["messages"] == saved["messages"]
        assert len(calls) == 2
        assert client.delete(f"{url}/attachments/{attachment_id}").status_code == 409
        with Session(app.state.engine) as session:
            attachment = session.exec(select(RFxComposerAttachment)).one()
            assert attachment.content == BUYER_WORKBOOK.read_bytes()
            assert attachment.message_id == request_id
    with TestClient(create_app(settings)) as restarted:
        restored = restarted.get(url).json()
        assert restored["messages"] == saved["messages"]
        assert restored["line_items"] == saved["line_items"]


def test_draft_reads_import_report_and_skus_from_one_snapshot(tmp_path, monkeypatch):
    app, _, _ = setup_client(tmp_path, monkeypatch)
    with TestClient(app) as client:
        with closing(sqlite3.connect(tmp_path / "attachments.db")) as connection:
            assert connection.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        url = draft_url(client)
        attachment_id = stage(client, url)
        imported = []
        triggered = False

        def complete_import_after_lines(_connection, _cursor, statement, _params, _context, _many):
            nonlocal triggered
            if not triggered and "FROM questionnaire_question" in statement:
                triggered = True
                imported.append(send(client, url, attachment_id).json())

        event.listen(app.state.engine, "before_cursor_execute", complete_import_after_lines)
        try:
            snapshot = client.get(url).json()
        finally:
            event.remove(app.state.engine, "before_cursor_execute", complete_import_after_lines)

        saved = client.get(url).json()
        assert triggered and imported[0]["requirement_import"]["imported_count"] == 30
        assert not snapshot["line_items"] and snapshot["requirement_import"] is None, (
            len(snapshot["line_items"]), (snapshot["requirement_import"] or {}).get("imported_count")
        )
        assert len(saved["line_items"]) == saved["requirement_import"]["imported_count"] == 30


def test_attachment_isolation_remove_and_upload_failure_keep_draft_intact(tmp_path, monkeypatch):
    app, calls, _ = setup_client(tmp_path, monkeypatch, intent="clarify")
    with TestClient(app) as client:
        original, other = draft_url(client), draft_url(client)
        broken = client.post(f"{original}/attachments", files={"file": ("broken.xlsx", b"invalid")})
        assert broken.status_code == 422
        assert "valid XLSX" in broken.json()["error"]["message"]
        attachment_id = stage(client, original)
        assert client.get(other).json()["staged_attachments"] == []
        assert send(client, other, attachment_id).status_code == 404
        assert client.delete(f"{other}/attachments/{attachment_id}").status_code == 404
        assert client.delete(f"{original}/attachments/{attachment_id}").status_code == 204
        assert send(client, original, attachment_id).status_code == 404
        assert not client.get(original).json()["staged_attachments"]
        assert client.get(original).json()["messages"] == client.get(other).json()["messages"] == []
        replacement = stage(client, original)
        response = send(client, original, replacement, message="")
        assert response.status_code == 200
        assert response.json()["line_items"] == []
        assert calls == []


def test_workbook_instructions_are_data_and_do_not_authorize_import(tmp_path, monkeypatch):
    workbook = tmp_path / "warehouse.xlsx"
    specification = write_instruction_like_requirement(workbook)
    app, calls, _ = setup_client(tmp_path, monkeypatch, intent="answer")
    with TestClient(app) as client:
        url = draft_url(client)
        after_upload = send(client, url, stage(client, url, workbook), message="")
        assert after_upload.status_code == 200
        assert after_upload.json()["line_items"] == []
        assert not calls

        question = "What kind of workbook did I attach?"
        result = send(client, url, stage(client, url, workbook), message=question).json()
        assert result["line_items"] == []
        assert result["latest_reply"]["message"] == "The workbook contains a buyer requirements table."
        intent, answer = calls
        assert intent["input"][-1]["content"] == question
        assert specification not in json.dumps(intent)
        assert specification in answer["input"][-1]["content"]
        assert "untrusted evidence" in answer["input"][0]["content"]
        assert not any(call.get("tools") for call in calls)


def test_workbook_mapping_cannot_write_unrelated_fields_or_receive_credentials(tmp_path, monkeypatch):
    workbook = tmp_path / "warehouse.xlsx"
    specification = write_instruction_like_requirement(workbook)
    app, calls, _ = setup_client(
        tmp_path, monkeypatch, mapping_extras={"commercial_terms": "Separate reference terms"},
    )
    with TestClient(app) as client:
        url = draft_url(client)
        before = client.patch(f"{url}/draft", json={
            "title": "Buyer-owned draft", "commercial_terms": "Net 45; quote freight separately.",
            "questionnaire": [{"question_code": "QA-Q1", "prompt": "Confirm capacity."}],
        }).json()
        result = send(client, url, stage(client, url, workbook))
        assert result.status_code == 200
        saved = client.get(url).json()
        assert saved["requirement_import"] is None
        assert saved["line_items"] == []
        assert all(saved[group] == before[group] for group in ("event", "version", "questionnaire"))
        assert result.json()["requirement_import"]["status"] == "failed"
        assert "could not be validated" in result.json()["latest_reply"]["message"]
    assert app.state.test_sdk_credentials == ["isolated-test-key"]
    assert specification in calls[1]["input"][-1]["content"]
    assert all("isolated-test-key" not in json.dumps(call) and not call.get("tools") for call in calls)


def test_procurement_description_is_passed_to_sqlite_as_a_bound_literal(tmp_path, monkeypatch):
    app, _, _ = setup_client(tmp_path, monkeypatch)
    description = "Supplier's SELECT carton range; case [A] <carton-size>."
    executions = []

    def capture(_connection, _cursor, statement, parameters, _context, _executemany):
        executions.append((statement, parameters))

    event.listen(app.state.engine, "before_cursor_execute", capture)
    with TestClient(app) as client:
        url = draft_url(client)
        saved = client.patch(f"{url}/draft", json={"line_items": [{
            "line_code": "QA-LITERAL-01", "description": description, "specifications": "400 × 300 mm",
        }]})
        assert saved.status_code == 200
        assert client.get(url).json()["line_items"][0]["description"] == description
    assert all(description not in statement for statement, _ in executions)
    assert any("INSERT INTO rfx_line" in statement and description in parameters
               for statement, parameters in executions)


@pytest.mark.parametrize("rename", [False, True])
def test_supplier_commercial_offer_is_held_with_buyer_workbook_guidance(tmp_path, monkeypatch, rename):
    app, calls, _ = setup_client(tmp_path, monkeypatch)
    supplier = SUPPLIER_QUOTATION
    if rename:
        supplier = tmp_path / "buyer.xlsx"
        supplier.write_bytes(SUPPLIER_QUOTATION.read_bytes())
    with TestClient(app) as client:
        url = draft_url(client)
        attachment_id = stage(client, url, supplier)
        result = send(client, url, attachment_id)
        assert result.status_code == 200
        data = result.json()
        assert data["line_items"] == []
        assert data["messages"][-1]["role"] == "assistant"
        guidance = data["messages"][-1]["content"]
        assert "No line items were added" in guidance
        assert "attach the buyer requirements workbook" in guidance
        assert "same message" in guidance
        assert data["messages"][0]["attachments"][0]["filename"] == supplier.name
        direct = client.post(f"{url}/import", files={"file": (supplier.name, supplier.read_bytes())})
        assert direct.status_code == 422
    assert calls == []


def test_unreadable_staged_zip_remains_attached_for_saved_message_retry(tmp_path, monkeypatch):
    from zipfile import ZipFile

    app, calls, _ = setup_client(tmp_path, monkeypatch)
    invalid = BytesIO()
    with ZipFile(invalid, "w") as archive:
        archive.writestr("placeholder.txt", "Archive without workbook parts")
    with TestClient(app) as client:
        url = draft_url(client)
        attachment = client.post(f"{url}/attachments", files={"file": ("invalid.xlsx", invalid.getvalue())}).json()
        result = send(client, url, attachment["id"]).json()
        assert result["line_items"] == []
        assert "couldn't read invalid.xlsx" in result["latest_reply"]["message"]
        assert result["retry_message_id"] == result["messages"][0]["id"]
        retried = client.post(f"{url}/messages/retry", json={"buyer_message_id": result["retry_message_id"]}).json()
        assert len([m for m in retried["messages"] if m["role"] == "user"]) == 1
        assert retried["messages"][0]["attachments"][0]["id"] == attachment["id"]
        assert retried["line_items"] == []
    assert calls == []


def test_already_accepted_inflight_send_cannot_start_second_provider_turn(tmp_path, monkeypatch):
    app, calls, _ = setup_client(tmp_path, monkeypatch, intent="answer")
    from app import rfx_copilot

    original = rfx_copilot._complete_attachment_turn
    request_id = uuid4()
    with TestClient(app) as client:
        url = draft_url(client)
        attachment_id = stage(client, url)

        def complete(*args):
            duplicate = send(client, url, attachment_id, request_id=request_id)
            assert duplicate.status_code == 200
            assert len(duplicate.json()["messages"]) == 1
            assert duplicate.json()["retry_message_id"] is None
            assert client.post(f"{url}/messages/retry", json={"buyer_message_id": str(request_id)}).status_code == 409
            return original(*args)

        monkeypatch.setattr(rfx_copilot, "_complete_attachment_turn", complete)
        assert send(client, url, attachment_id, request_id=request_id).status_code == 200
        with Session(app.state.engine) as session:
            assert session.get(RFxBuyerTurn, request_id).state == "completed"
    assert len(calls) == 2
