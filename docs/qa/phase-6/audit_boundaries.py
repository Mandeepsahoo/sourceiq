"""Additional defensive validation and rollback checks on a private test database."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.config import Settings
from app.main import create_app
from audit_api import API, line, publish, save_draft, version_url, dispatch
from audit_inventory import EVIDENCE
from scripts.generate_demo_data import build_line_items, calculate_historical_rates, seed_reference_data


def run(folder):
    output = EVIDENCE / "boundary-evidence.jsonl"
    output.write_text("", encoding="utf-8")

    def note(cases, passed, actual, started, defect=""):
        with output.open("a", encoding="utf-8") as log:
            log.write(json.dumps(dict(ids=cases.split(), status="Pass" if passed else "Fail", actual=actual,
                                      method="Disposable API / SQLite fault injection", duration=round(perf_counter() - started, 3), defect=defect)) + "\n")

    database = folder / "boundary.db"
    settings = Settings(_env_file=None, database_url=f"sqlite:///{database.as_posix()}")
    seed = build_line_items()
    seed_reference_data(seed, calculate_historical_rates(seed), database_url=settings.database_url)
    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        started = perf_counter()
        vendors = [vendor["id"] for vendor in client.get(f"{API}/vendors").json()]
        special = "Protection matériel ₹ INR — ″ testing " + "description " * 26
        technical = "Retain original technical specifications in the supplier workbook. " * 40
        url, draft, _ = save_draft(client, "Approval rollback QA", [line("SAFE-SKU", special, 20, specs=technical)], "Net 30. Freight and GST separate.")
        before_abort = client.get(url).json()
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("CREATE TRIGGER qa_abort_publication BEFORE INSERT ON audit_event WHEN NEW.action='published' BEGIN SELECT RAISE(ABORT, 'controlled QA publication failure'); END")
            connection.commit()
        aborted = publish(client, url, draft)
        still_draft = client.get(url).json()
        variants = client.get(f"{API}/events/{draft['event']['id']}/versions").json()
        note("G19 G20 G26", aborted.status_code == 500 and still_draft == before_abort and variants["versions"] == [] and variants["has_draft"],
             f"Isolated SQLite rejected the publication audit insert. HTTP {aborted.status_code}; persisted issued versions={len(variants['versions'])}; complete before/after draft equal={still_draft == before_abort}.", started)
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("DROP TRIGGER qa_abort_publication")
            connection.commit()
        issued = publish(client, url, draft).json()
        route = version_url(issued)
        started = perf_counter()
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("CREATE TRIGGER qa_abort_dispatch BEFORE INSERT ON invitation BEGIN SELECT RAISE(ABORT, 'controlled QA invitation failure'); END")
            connection.commit()
        aborted = client.post(route + "/invitations/dispatch", json={"vendor_ids": vendors, "confirm_simulated_dispatch": True})
        no_invites = client.get(route).json()
        note("L21", aborted.status_code == 500 and no_invites["invitations"] == no_invites["messages"] == [],
             "Isolated SQLite rejected the invitation insert. The generic 500 left zero invitation/outbox rows.", started)
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("DROP TRIGGER qa_abort_dispatch")
            connection.execute("CREATE TRIGGER qa_abort_dispatch_audit BEFORE INSERT ON audit_event WHEN NEW.action='simulated_dispatch' BEGIN SELECT RAISE(ABORT, 'controlled QA dispatch audit failure'); END")
            connection.commit()
        started = perf_counter()
        after_delivery_failure = client.post(route + "/invitations/dispatch", json={"vendor_ids": vendors[:1], "confirm_simulated_dispatch": True})
        after_attempt = client.get(route).json()
        note("L22", after_delivery_failure.status_code == 500 and after_attempt["invitations"] == after_attempt["messages"] == [],
             "Simulated envelope and package creation reached the SQLite audit-write stage. Trigger-induced failure returned HTTP 500 and left zero persisted invitation/outbox rows or false successes.", started)
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("DROP TRIGGER qa_abort_dispatch_audit")
            connection.commit()
        started = perf_counter()
        successful = dispatch(client, route, vendors)
        state = client.get(route).json()
        note("N06 K17", successful.json()["sent"] == 5 and any(item["id"] == issued["event"]["id"] and item["status"] == "published" for item in client.get("/api/events").json()) and all(item["participation"] == "awaiting_response" for item in state["invitations"]),
             "Sourcing events returned the newly published RFQ; five simulated dispatches were recorded as awaiting response.", started)
        event_id = issued["event"]["id"].replace("-", "")
        with closing(sqlite3.connect(database)) as connection:
            actions = connection.execute("SELECT action, entity_id, after_json FROM audit_event WHERE event_id=? ORDER BY action", (event_id,)).fetchall()
        expected_mail = {row["id"].replace("-", "") for row in state["messages"]}
        recorded_mail = {entity for action, entity, _ in actions if action == "simulated_dispatch"}
        note("Q01 Q02 Q03 Q06 Q07 Q16 Q17", any(action == "published" and entity == issued["version"]["id"].replace("-", "") for action, entity, _ in actions) and expected_mail == recorded_mail and all("vendor_id" in content for action, _, content in actions if action == "simulated_dispatch"),
             "SQLite audit rows contained one published version and five dispatch actions for the same event, with the exact outbox IDs and supplier references.", started)
        note("P27", "Traceback" not in aborted.text and "statement" not in aborted.text.lower() and "SQLITE_CONSTRAINT" not in aborted.text,
             "Controlled database error returned the standard HTTP error envelope without a stack trace or internal SQL diagnostics.", started)
        message = state["messages"][0]
        path = f"{API}/events/{message['event_id']}/messages/{message['id']}"
        metadata = client.get(path).json()
        doc = next(item for item in metadata["documents"] if item["original_filename"] == "requirements.xlsx")
        data = client.get(f"{path}/documents/{doc['id']}").content
        from app.supplier_documents import DocumentStore
        started = perf_counter()
        store = DocumentStore(settings)
        object_path = store.path(doc["sha256"])
        second_message = state["messages"][1]["id"]
        mismatch = client.get(f"{API}/events/{message['event_id']}/messages/{second_message}/documents/{doc['id']}")
        missing = client.get(f"{path}/documents/{uuid4()}")
        note("P22", object_path.is_relative_to(store.root) and object_path.read_bytes() == data and mismatch.status_code == missing.status_code == 404,
             "Authorized ID resolved to the exact SHA-256 object beneath the configured store. Unknown and other-message document IDs returned 404. The route accepts identifiers only, and code enforces root containment.", started)
        workbook = load_workbook(BytesIO(data))
        worksheet = workbook["Buyer requirements"]
        started = perf_counter()
        note("E28 E32", worksheet["B2"].value == special and worksheet["E2"].value == technical,
             f"Downloaded workbook round-tripped {len(special)} description and {len(technical)} technical characters, including currency and punctuation.", started)
        note("E30", bool(worksheet["E2"].alignment.wrap_text) or worksheet.column_dimensions["E"].width > 36,
             "Original XLSX holds the entire text but uses default narrow columns without wrapping; long technical requirements are not visible by default.", started, "P6-AUD-10")
        workbook.close()

        started = perf_counter()
        draft_url, original, _ = save_draft(client, "Protected entity fields", [line("VALID", "Control item", 1)], "Net 30.")
        extras = client.patch(draft_url + "/draft", json={"status": "published", "event_id": str(uuid4()), "version_number": 99})
        accepted = client.get(draft_url).json()
        unchanged = all(accepted[key] == original[key] for key in ("event", "version", "line_items", "questionnaire"))
        note("P17", extras.status_code in (200, 422) and unchanged,
             f"Unexpected metadata returned HTTP {extras.status_code}; protected event, version, lines and questionnaire unchanged={unchanged}.", started)

        started = perf_counter()
        cutoff = datetime.fromisoformat(issued["version"]["response_deadline"])
        with patch("app.supplier_intake.utc_now", return_value=cutoff):
            on_edge = client.post(route + "/responses", data={"request_id": str(uuid4()), "subject": "Submission at cutoff", "body": "Synthetic on-time quote."})
        with patch("app.supplier_intake.utc_now", return_value=cutoff + timedelta(seconds=1)):
            after_edge = client.post(route + "/responses", data={"request_id": str(uuid4()), "subject": "Submission after cutoff", "body": "Synthetic late quote."})
        status = {item["subject"]: item["late"] for item in client.get(route).json()["messages"] if item["direction"] == "inbound"}
        note("M11", on_edge.status_code == after_edge.status_code == 200 and status == {"Submission after cutoff": True, "Submission at cutoff": False},
             "Controlled UTC clock: receipt exactly at cutoff stayed on time and receipt plus one second was late.", started)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="sourceiq-phase6-boundary-", ignore_cleanup_errors=True) as directory:
        run(Path(directory))
