from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from json import loads
from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest
from sqlmodel import Session, select

from app.config import Settings
from app.main import create_app
from app.models import (AnalysisRun, Attachment, AuditEvent, AwardScenario, ExtractedQuoteLine, ExtractionRun,
                        Invitation, MailboxMessage, NormalizedQuoteLine, QualificationDecision, RFxVersion, Submission)
from app.supplier_documents import MAX_FILE_BYTES
from app.supplier_mail import FIXTURES, SYNTHETIC_QUOTES
from scripts.generate_demo_data import build_line_items, calculate_historical_rates, seed_reference_data


API = "/api/distribution"


@pytest.fixture
def setup(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'phase6.db'}")
    items = build_line_items()
    seed_reference_data(items, calculate_historical_rates(items), database_url=settings.database_url)
    app = create_app(settings)
    with TestClient(app) as client:
        opened = client.post(f"{API}/demo/open")
        assert opened.status_code == 200, opened.text
        event = opened.json()["event_id"]
        copilot = f"/api/rfx/conversations/{opened.json()['conversation_id']}"
        vendors = client.get(f"{API}/vendors").json()
        assert len(vendors) == 5
        yield app, client, event, copilot, vendors


def publish(client, copilot):
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    edited = client.patch(f"{copilot}/draft", json={"response_deadline": future})
    assert edited.status_code == 200, edited.text
    response = client.post(f"{copilot}/publish", json={"confirm": True})
    assert response.status_code == 200, response.text
    return response.json()


def selection(vendors):
    return {"vendor_ids": [vendor["id"] for vendor in vendors]}


def sent(client, workspace, vendors):
    response = client.post(f"{workspace}/invitations/dispatch", json={**selection(vendors), "confirm_simulated_dispatch": True})
    assert response.status_code == 200, response.text
    return response.json()


def record(client, workspace, subject, body="", vendor_id=None, predecessor_id=None, request_id=None, files=None):
    payload = {"subject": subject, "body": body, "sender": "quotes@fixture.example", "request_id": str(request_id or uuid4())}
    if vendor_id:
        payload["vendor_id"] = vendor_id
    if predecessor_id:
        payload["predecessor_id"] = predecessor_id
    return client.post(f"{workspace}/responses", data=payload, files=files)


def message(client, event, message_id):
    response = client.get(f"{API}/events/{event}/messages/{message_id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_private_budget_is_blocked_before_publication_and_excluded_from_clean_packages(setup):
    app, client, event, copilot, vendors = setup
    private = "Buyer-only budget INR 4 crore. Private negotiation strategy."
    original = client.get(copilot).json()["version"]["commercial_terms"]
    saved = client.patch(f"{copilot}/draft", json={"commercial_terms": original + "\n" + private})
    assert saved.status_code == 200 and any("Buyer-only notes" in item for item in saved.json()["missing_required_fields"])
    assert client.post(f"{copilot}/publish", json={"confirm": True}).status_code == 422
    assert client.patch(f"{copilot}/draft", json={"commercial_terms": original, "buyer_private_notes": private}).status_code == 200
    version_id = publish(client, copilot)["version"]["id"]
    route = f"{API}/events/{event}/versions/{version_id}"
    preview = client.post(f"{route}/invitations/preview", json=selection(vendors[:1]))
    assert preview.status_code == 200 and private not in preview.text
    assert sent(client, route, vendors[:1])["sent"] == 1
    workspace = client.get(route)
    assert private not in workspace.text
    outbox = workspace.json()["messages"][0]
    detail = message(client, event, outbox["id"])
    for document in detail["documents"]:
        package = client.get(f"{API}/events/{event}/messages/{outbox['id']}/documents/{document['id']}")
        assert package.status_code == 200 and private.encode() not in package.content
    # Represent a legacy, already-issued unsafe version without weakening the publication API.
    with Session(app.state.engine) as session:
        version = session.get(RFxVersion, UUID(version_id))
        version.commercial_terms += "\n" + private
        session.commit()
    assert client.get(route).json()["supplier_release_issue"]
    assert client.post(f"{route}/invitations/preview", json=selection(vendors[1:2])).status_code == 409
    assert client.post(f"{route}/invitations/dispatch", json={**selection(vendors[1:2]), "confirm_simulated_dispatch": True}).status_code == 409
    assert client.get(f"{API}/events/{event}/messages/{outbox['id']}").status_code == 409
    assert all(client.get(f"{API}/events/{event}/messages/{outbox['id']}/documents/{doc['id']}").status_code == 409 for doc in detail["documents"])


def test_dispatch_preserves_successes_and_retries_one_failed_supplier(setup, monkeypatch):
    from app import distribution
    from fastapi import HTTPException

    app, client, event, copilot, vendors = setup
    version_id = publish(client, copilot)["version"]["id"]
    route = f"{API}/events/{event}/versions/{version_id}"
    target = vendors[2]["id"]
    invite = distribution.provider.invite

    def failed_invite(requirements, vendor):
        if str(vendor.id) == target:
            raise HTTPException(503, "Synthetic transient provider failure")
        return invite(requirements, vendor)

    monkeypatch.setattr(distribution.provider, "invite", failed_invite)
    batch = sent(client, route, vendors)
    assert batch["sent"] == 4 and len(batch["failures"]) == 1
    failed = batch["failures"][0]
    assert failed["vendor_id"] == target and "Retry" in failed["reason"]
    with TestClient(create_app(app.state.settings)) as restarted:
        workspace = restarted.get(route).json()
        row = next(row for row in workspace["invitations"] if row["vendor_id"] == target)
        assert len(workspace["messages"]) == 4
        assert row["id"] == failed["invitation_id"] and row["participation"] == "dispatch_failed"
        assert row["dispatch_attempts"] == 1 and row["outbox_id"] is None
        monkeypatch.setattr(distribution.provider, "invite", invite)
        assert sent(restarted, route, vendors[2:3]) == {"sent": 1, "already_sent": 0}
        assert sent(restarted, route, vendors) == {"sent": 0, "already_sent": 5}
        latest = restarted.get(route).json()
        retried = next(row for row in latest["invitations"] if row["vendor_id"] == target)
        assert len(latest["messages"]) == 5 and retried["id"] == row["id"]
        assert retried["dispatch_attempts"] == 2 and retried["dispatch_error"] is None
        assert latest["requirements"] == workspace["requirements"]
    with Session(app.state.engine) as session:
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "simulated_dispatch_failed")).all()) == 1


def test_published_review_reads_issued_version_and_invitation_status_without_writes(setup, monkeypatch):
    from app import rfx_copilot

    _, client, event, copilot, vendors = setup
    published = publish(client, copilot)
    route = f"{API}/events/{event}/versions/{published['version']['id']}"
    sent(client, route, vendors[:1])
    before = client.get(copilot).json()
    workspace = client.get(route).json()
    calls = []

    def review(**request):
        calls.append(request)
        return SimpleNamespace(output_text='{"message":"The issued RFx has one supplier awaiting a response."}')

    monkeypatch.setattr(rfx_copilot, "_client", lambda _: SimpleNamespace(responses=SimpleNamespace(create=review)))
    result = client.post(f"{copilot}/messages", json={"message": "Summarize the issued RFx and invitation status."})
    assert result.status_code == 200 and "awaiting a response" in result.json()["latest_reply"]["message"]
    assert len(calls) == 1 and "tools" not in calls[0] and calls[0]["store"] is False
    facts = loads(calls[0]["input"][1]["content"])
    assert published["event"]["title"] == facts["issued_requirements"]["title"]
    assert facts["invitation_tracking"][0]["status"] == "awaiting_response"
    assert client.post(f"{copilot}/messages", json={"message": "Please change the response deadline."}).status_code == 409
    assert client.get(copilot).json() == before and client.get(route).json() == workspace


def test_validation_blocks_unresolved_scope_and_preserves_saved_skus_and_cutoff(setup):
    _, client, _, copilot, _ = setup
    route = f"{copilot}/draft"
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    saved = client.patch(route, json={"response_deadline": future}).json()
    line = {key: value for key, value in saved["line_items"][0].items() if key != "source_reference"}
    duplicate = [{**line, "requested_quantity": "4"},
                 {**line, "line_code": line["line_code"].lower(), "requested_quantity": "5"}]
    response = client.patch(route, json={"line_items": duplicate, "title": "This change should be rolled back"})
    assert response.status_code == 422 and "Duplicate line item code" in response.text
    assert client.get(copilot).json() == {key: value for key, value in saved.items() if key != "updated_fields"}

    cleared = client.patch(route, json={"response_deadline": None}).json()
    assert cleared["version"]["response_deadline"] is None
    assert "response deadline" in cleared["missing_required_fields"]
    assert client.post(f"{copilot}/publish", json={"confirm": True}).status_code == 422
    restored = client.patch(route, json={"response_deadline": future}).json()
    original = restored["version"]["commercial_terms"]
    protected = client.patch(route, json={"line_items": [line]})
    assert protected.status_code == 422 and "historical spend records" in protected.text
    invalid_basis = {"quantity_period": "annual", "allocations": [{"location": "Gurugram", "percent": 70}, {"location": "Hyderabad", "percent": 50}]}
    assert client.patch(route, json={"procurement_basis": invalid_basis}).status_code == 422
    other_lines = [{key: value for key, value in item.items() if key != "source_reference"} for item in saved["line_items"][1:]]
    edited = client.patch(route, json={"commercial_terms": original + "\nDeliver 70% to Gurugram and 50% to Hyderabad. Quantity basis unresolved.",
                                      "unresolved_requirements": ["Confirm annual quantity"],
                                      "line_items": [{**line, "requested_uom": "crateful", "specifications": "Strength TBD"}, *other_lines]}).json()
    assert len([item for item in edited["missing_required_fields"] if any(term in item for term in
               ("unit of measure", "open requirement", "add up to 100%", "Confirm annual quantity"))]) == 5
    assert client.post(f"{copilot}/publish", json={"confirm": True}).status_code == 422


def test_publish_and_dispatch_five_immutable_packages(setup):
    app, client, event, copilot, vendors = setup
    premature = client.post(f"{copilot}/publish", json={"confirm": True})
    assert premature.status_code == 422 and "deadline" in premature.json()["error"]["message"]
    assert client.post(f"{copilot}/publish", json={"confirm": False}).status_code == 422
    draft = client.get(copilot).json()["version"]["id"]
    assert client.post(f"{API}/events/{event}/versions/{draft}/invitations/preview", json=selection(vendors)).status_code == 404
    published = publish(client, copilot)
    version = published["version"]["id"]
    workspace = f"{API}/events/{event}/versions/{version}"
    preview = client.post(f"{workspace}/invitations/preview", json=selection(vendors))
    assert preview.status_code == 200 and len(preview.json()) == 5, preview.text
    assert all(event in item["body"] and item["recipient"].endswith(".invalid") for item in preview.json())
    assert all(len(item["filenames"]) == 3 for item in preview.json())
    assert client.post(f"{workspace}/invitations/dispatch", json=selection(vendors)).status_code == 422

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: sent(client, workspace, vendors), range(2)))
    assert sorted(result["sent"] for result in results) == [0, 5]
    assert sum(result["already_sent"] for result in results) == 5
    data = client.get(workspace).json()
    assert len(data["messages"]) == len(data["invitations"]) == 5
    assert data["received_count"] == data["unmatched_count"] == data["late_count"] == 0
    assert all(row["version_id"] == version and row["direction"] == "outbound" for row in data["messages"])
    original = message(client, event, data["messages"][0]["id"])
    documents = {document["original_filename"]: document for document in original["documents"]}
    base = f"{API}/events/{event}/messages/{original['id']}/documents"
    for name, count in (("requirements.xlsx", 31), ("supplier-questionnaire.xlsx", 16)):
        received = client.get(f"{base}/{documents[name]['id']}")
        assert received.status_code == 200 and "attachment;" in received.headers["content-disposition"]
        assert sha256(received.content).hexdigest() == documents[name]["sha256"]
        with BytesIO(received.content) as content:
            workbook = load_workbook(content, read_only=True)
            assert len(list(workbook.active.values)) == count
            workbook.close()
    with Session(app.state.engine) as session:
        assert len(session.exec(select(Invitation)).all()) == 5
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "simulated_dispatch")).all()) == 5


def test_all_original_fixture_formats_are_received_once_and_survive_restart(setup):
    app, client, event, copilot, vendors = setup
    version = publish(client, copilot)["version"]["id"]
    workspace = f"{API}/events/{event}/versions/{version}"
    assert client.post(f"{workspace}/responses/simulate", json={}).status_code == 409
    sent(client, workspace, vendors)
    reply = client.post(f"{workspace}/responses/simulate", json={"vendor_id": vendors[0]["id"]})
    assert reply.status_code == 200 and not reply.json()[0]["duplicate"], reply.text
    all_replies = client.post(f"{workspace}/responses/simulate", json={})
    assert all_replies.status_code == 200 and len(all_replies.json()) == 5, all_replies.text
    assert sum(result["duplicate"] for result in all_replies.json()) == 1
    assert all(result["duplicate"] for result in client.post(f"{workspace}/responses/simulate", json={}).json())
    received = client.get(workspace).json()
    assert received["received_count"] == 5
    assert sum(invitation["response_count"] for invitation in received["invitations"]) == 5
    assert all(invitation["participation"] == "received" for invitation in received["invitations"])
    assert client.get(f"{API}/inbox?limit=2").json()["total"] == 5

    with TestClient(create_app(app.state.settings)) as restarted:
        for result in all_replies.json():
            original = message(restarted, event, result["message_id"])
            assert original["in_reply_to_id"] and original["processing_status"] == "awaiting_extraction"
            vendor = next(vendor for vendor in vendors if vendor["id"] == original["vendor_id"])
            quote = SYNTHETIC_QUOTES[vendor["vendor_code"]]
            names = {doc["original_filename"] for doc in original["documents"]}
            assert quote in names and len(names) == 4
            assert bool(original["body"].strip()) == quote.endswith(".eml")
            for document in original["documents"]:
                response = restarted.get(f"{API}/events/{event}/messages/{original['id']}/documents/{document['id']}")
                source = (FIXTURES / "source_documents" / document["original_filename"]).read_bytes()
                assert response.content == source
                assert document["sha256"] == sha256(source).hexdigest()
            handoff = restarted.get(f"{API}/events/{event}/responses/{original['submission_id']}/handoff").json()
            assert handoff["revision"] == 1 and handoff["version_id"] == version
            assert handoff["email_body"] == original["body"] and len(handoff["documents"]) == 4
            assert all(".." not in doc["storage_key"] and len(doc["storage_key"]) == 67 for doc in handoff["documents"])
    with Session(app.state.engine) as session:
        for table in (ExtractionRun, ExtractedQuoteLine, NormalizedQuoteLine, QualificationDecision, AnalysisRun, AwardScenario):
            assert not session.exec(select(table)).first()
        assert len(session.exec(select(Submission)).all()) == 5
        assert len(session.exec(select(Attachment)).all()) == 20


def test_email_only_duplicate_revision_and_unmatched_association(setup):
    _, client, event, copilot, vendors = setup
    version = publish(client, copilot)["version"]["id"]
    workspace = f"{API}/events/{event}/versions/{version}"
    sent(client, workspace, vendors[:2])
    invitations = client.get(workspace).json()["invitations"]
    for invitation, status in zip(invitations, ("acknowledged", "declined"), strict=True):
        assert client.patch(f"{workspace}/invitations/{invitation['id']}", json={"status": status}).status_code == 204
    assert {row["participation"] for row in client.get(workspace).json()["invitations"]} == {"acknowledged", "declined"}
    vendor = vendors[0]["id"]
    request_id = uuid4()
    initial = record(client, workspace, "Initial email quote", "Original price subject to terms.\n", vendor, request_id=request_id)
    assert initial.status_code == 200, initial.text
    saved = message(client, event, initial.json()["message_id"])
    assert not saved["documents"] and saved["body"].endswith("\n")
    repeated = record(client, workspace, "Initial email quote", "Original price subject to terms.\n", vendor, request_id=request_id)
    assert repeated.json() == {"message_id": saved["id"], "duplicate": True}
    assert record(client, workspace, "Changed message", "Different text", vendor, request_id=request_id).status_code == 409
    assert record(client, workspace, "New terms", "Revised email", vendor).status_code == 409

    files = [("files", ("support.txt", b"Supplier technical memo", "text/plain")),
             ("files", ("memo.txt", b"Supplier technical memo", "text/plain"))]
    made = record(client, workspace, "Revised note", "New terms in attachment", vendor, saved["submission_id"], files=files)
    assert made.status_code == 200, made.text
    revised = message(client, event, made.json()["message_id"])
    assert revised["supersedes_submission_id"] == saved["submission_id"]
    assert [history["revision_number"] for history in revised["history"]] == [2, 1]
    assert sum(doc["duplicate"] for doc in revised["documents"]) == 1
    unchanged = message(client, event, saved["id"])
    assert unchanged["body"] == saved["body"] and unchanged["documents"] == []

    unmatched = record(client, workspace, "Reply from unknown supplier", "Original message without vendor match.")
    assert unmatched.status_code == 200
    unmatched_id = unmatched.json()["message_id"]
    original = message(client, event, unmatched_id)
    assert original["processing_status"] == "needs_association"
    association = f"{API}/events/{event}/messages/{unmatched_id}/associate"
    assert client.patch(association, json={"vendor_id": vendors[1]["id"], "version_id": version}).status_code == 200
    associated = message(client, event, unmatched_id)
    assert associated["body"] == original["body"] and associated["created_at"] == original["created_at"]
    assert associated["vendor_id"] == vendors[1]["id"] and associated["processing_status"] == "awaiting_extraction"
    assert client.patch(association, json={"vendor_id": vendor, "version_id": version}).status_code == 409


def test_version_revision_preserves_published_scope_and_older_late_replies(setup, monkeypatch):
    app, client, event, copilot, vendors = setup
    version = publish(client, copilot)["version"]["id"]
    original = f"{API}/events/{event}/versions/{version}"
    sent(client, original, vendors[:1])
    initial_issued = client.get(original).json()["requirements"]
    assert client.post(f"{original}/revision", json={"reason": "Increase requirement scope"}).status_code == 201
    assert client.post(f"{original}/revision", json={"reason": "Second draft"}).status_code == 409
    current = client.get(f"/api/rfx/conversations/by-event/{event}").json()
    updated = f"/api/rfx/conversations/{current['conversation_id']}"
    assert updated != copilot
    changed = client.patch(f"{updated}/draft", json={"title": "Revised scope", "objective": "A different award scope", "delivery_location": "Mumbai"})
    assert changed.status_code == 200, changed.text
    next_version = publish(client, updated)["version"]["id"]
    next_url = f"{API}/events/{event}/versions/{next_version}"
    next_workspace = client.get(next_url).json()
    assert next_workspace["requirements"]["title"] == "Revised scope"
    assert next_workspace["requirements"]["predecessor_id"] == version
    assert next_workspace["requirements"]["revision_reason"] == "Increase requirement scope"
    assert next_workspace["fixture_issue"]
    assert client.post(f"{next_url}/responses/simulate", json={}).status_code == 409
    old = client.get(original).json()["requirements"]
    assert old == {**initial_issued, "status": "superseded"}
    assert client.get(copilot).json()["event"]["title"] == initial_issued["title"]
    assert client.patch(f"{copilot}/draft", json={"title": "Overwrite"}).status_code == 409
    assert client.post(f"{original}/invitations/preview", json=selection(vendors)).status_code == 409

    cutoff = datetime.fromisoformat(old["response_deadline"])
    monkeypatch.setattr("app.supplier_intake.utc_now", lambda: cutoff + timedelta(seconds=1))
    received = record(client, original, "Late reply for the first issue", "Original scope response", vendors[0]["id"])
    assert received.status_code == 200
    late = message(client, event, received.json()["message_id"])
    assert late["late"] and late["older_version"] and late["version_id"] == version
    assert client.get(original).json()["late_count"] == 1
    assert client.get(next_url).json()["received_count"] == 0

    other_event = client.post("/api/rfx/conversations").json()["event"]["id"]
    assert client.get(f"{API}/events/{other_event}/messages/{late['id']}").status_code == 404
    assert client.get(f"{API}/events/{other_event}/responses/{late['submission_id']}/handoff").status_code == 404
    with Session(app.state.engine) as session:
        assert len([row for row in session.exec(select(RFxVersion)).all() if row.published_at]) == 2


def test_unsupported_files_and_storage_failure_do_not_create_messages(setup, tmp_path, monkeypatch):
    app, client, event, copilot, _ = setup
    version = publish(client, copilot)["version"]["id"]
    workspace = f"{API}/events/{event}/versions/{version}"
    unsupported = record(client, workspace, "Unsupported", files=[("files", ("offer.rtf", b"RFQ", "text/rtf"))])
    assert unsupported.status_code == 415 and "unsupported" in unsupported.json()["error"]["message"]
    invalid_type = record(client, workspace, "Unreadable", files=[("files", ("offer.pdf", b"not a PDF", "application/pdf"))])
    assert invalid_type.status_code == 415
    oversized = record(client, workspace, "Oversized", files=[("files", ("offer.txt", b"x" * (MAX_FILE_BYTES + 1), "text/plain"))])
    assert oversized.status_code == 413
    assert record(client, workspace, "No body, no file").status_code == 422

    storage_file = tmp_path / "unavailable-storage"
    storage_file.write_bytes(b"unavailable")
    request_id = uuid4()
    upload = [("files", ("offer.txt", b"supplier text", "text/plain"))]
    with monkeypatch.context() as patch:
        patch.setattr(app.state.settings, "supplier_storage_dir", storage_file)
        failed = record(client, workspace, "Retry after storage failure", request_id=request_id, files=upload)
        assert failed.status_code == 503
    assert client.get(workspace).json()["received_count"] == 0
    stored = record(client, workspace, "Retry after storage failure", request_id=request_id, files=upload)
    assert stored.status_code == 200, stored.text
    data = message(client, event, stored.json()["message_id"])
    assert len(data["documents"]) == 1
    with Session(app.state.engine) as session:
        assert len(session.exec(select(MailboxMessage)).all()) == 1


def test_manual_eml_preserves_original_headers_body_and_mime_documents(setup):
    _, client, event, copilot, vendors = setup
    version = publish(client, copilot)["version"]["id"]
    workspace = f"{API}/events/{event}/versions/{version}"
    from email.message import EmailMessage
    from email import policy

    email = EmailMessage(policy=policy.SMTP)
    email["From"] = "Quotations <quote@vendor.example>"
    email["To"] = "buyer@sourceiq.example"
    email["Subject"] = "Original supplier reply"
    email["Message-ID"] = "<supplier-reference@vendor.example>"
    email.set_content("Line prices and conditions appear below.\nOriginal language retained.")
    email.add_attachment(b"supplier terms", maintype="text", subtype="plain", filename="terms.txt")
    original = email.as_bytes()
    files = [("files", ("reply.eml", original, "message/rfc822"))]
    uploaded = record(client, workspace, "", vendor_id=vendors[0]["id"], files=files)
    assert uploaded.status_code == 200, uploaded.text
    saved = message(client, event, uploaded.json()["message_id"])
    assert saved["source_message_id"] == "<supplier-reference@vendor.example>"
    assert saved["subject"] == "Original supplier reply" and "Original language retained." in saved["body"]
    documents = {row["original_filename"]: row for row in saved["documents"]}
    assert set(documents) == {"reply.eml", "terms.txt"}
    stored = client.get(f"{API}/events/{event}/messages/{saved['id']}/documents/{documents['reply.eml']['id']}")
    assert stored.content == original
    assert record(client, workspace, "", vendor_id=vendors[0]["id"], files=files).json()["duplicate"]
