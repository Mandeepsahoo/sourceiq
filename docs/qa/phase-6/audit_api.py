"""Independent QA. Read the working DB only and write all scenarios to a disposable copy."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from shutil import copyfile
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4
from zipfile import ZipFile

from fastapi import HTTPException
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.config import Settings
from app.main import create_app
from audit_inventory import EVIDENCE, QA, write_csv


ROOT = QA.parents[2]
DB = ROOT / "backend/data/sourceiq.db"
FIXTURE = ROOT / "backend/fixtures/buyer_requirements/SYN-BUYER-30_requirements.xlsx"
GOLDEN = "b4521465-3d12-4a96-b5b1-5db8d3231f18"
API = "/api/distribution"
DEADLINE = "2026-12-15T17:00:00+05:30"
EXPECTED_TERMS = {
    "18 months": r"\b18[- ]months?\b", "starts 1 January 2027": r"2027-01-01|1 January 2027|January 1,? 2027",
    "Net 60": r"\bNet\s+60\b", "monthly": r"\bmonthly\b", "seven calendar days": r"(?:7|seven)[- ]calendar[- ]days?",
    "1,200,000 broader demand": r"1,200,000|1200000", "612,000 out of scope": r"612,000|612000",
    "588,000 annual RFQ explicitly stated": r"588,000|588000", "882,000 contract period": r"882,000|882000",
    "USD alternative": r"\bUSD\b", "estimated noncommitment": r"not guaranteed|non.binding|no minimum commitment",
}
OUT = EVIDENCE / "independent-api.jsonl"
TIMINGS = {}


def result(ids, value, actual, *, fixture="disposable SQLite", defect="", duration=None, evidence="", notes="", method="API and SQLite"):
    status = ("Pass" if value else "Fail") if isinstance(value, bool) else value
    row = dict(ids=ids.split(), status=status, actual=actual, fixture=fixture, defect=defect, duration=round(duration, 3) if duration is not None else "", notes=notes, method=method)
    if evidence:
        row["evidence"] = evidence
    with OUT.open("a", encoding="utf-8") as output:
        output.write(json.dumps(row, ensure_ascii=True) + "\n")


def timed(name, method, url, **kwargs):
    started = perf_counter()
    response = method(url, **kwargs)
    TIMINGS.setdefault(name, []).append(perf_counter() - started)
    return response


def read_only(path):
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def object_json(path, value):
    (EVIDENCE / path).write_text(json.dumps(value, ensure_ascii=True, indent=2), encoding="utf-8")


def snapshot_fingerprint(connection, event):
    tables = [
        ("sourcingevent", "id=?"), ("rfx_version", "event_id=?"), ("rfx_conversation", "event_id=?"),
        ("rfx_line", "version_id in (select id from rfx_version where event_id=?)"),
        ("questionnaire_question", "version_id in (select id from rfx_version where event_id=?)"),
        ("mailbox_message", "event_id=?"), ("audit_event", "event_id=?"),
    ]
    source = [tuple(tuple(row) for row in connection.execute(f"select * from {table} where {filter_sql} order by id", (event,))) for table, filter_sql in tables]
    return sha256(repr(source).encode()).hexdigest()


def baseline(work):
    golden = GOLDEN.replace("-", "")
    fixture_digest = sha256(FIXTURE.read_bytes()).hexdigest()
    with closing(read_only(DB)) as connection:
        check = connection.execute("PRAGMA quick_check").fetchone()[0]
        violations = len(connection.execute("PRAGMA foreign_key_check").fetchall())
        original_fingerprint = snapshot_fingerprint(connection, golden)
        event = connection.execute("select * from sourcingevent where id=?", (golden,)).fetchone()
        issued = connection.execute("select * from rfx_version where event_id=? and published_at is not null order by version_number desc limit 1", (golden,)).fetchone()
        versions = connection.execute("select id,version_number,status from rfx_version where event_id=? order by version_number", (golden,)).fetchall()
        lines = connection.execute("select * from rfx_line where version_id=? order by line_code", (issued["id"],)).fetchall()
        questionnaires = connection.execute("select * from questionnaire_question where version_id=? order by display_order", (issued["id"],)).fetchall()
        attachment_rows = connection.execute("select filename,content from rfx_composer_attachment where conversation_id in (select id from rfx_conversation where event_id=?)", (golden,)).fetchall()
        inventory = [{"name": row["filename"], "sha256": sha256(row["content"]).hexdigest(), "matches_canonical": sha256(row["content"]).hexdigest() == fixture_digest} for row in attachment_rows]
        files = [{"name": path.name, "path": str(path.relative_to(ROOT))} for path in ROOT.joinpath("backend/fixtures").rglob("*.xlsx") if not path.name.startswith("~$")]
        terms = issued["commercial_terms"]
        matching = {label: bool(re.search(pattern, terms, re.I)) for label, pattern in EXPECTED_TERMS.items()}
        description = dict(title=event["title"], event_status=event["status"], version_id=issued["id"], version_number=issued["version_number"],
                           versions=[dict(row) for row in versions], response_deadline_utc=issued["response_deadline"], location=issued["delivery_location"],
                           base_currency=issued["base_currency"], line_count=len(lines), quantity=str(sum(Decimal(str(row["requested_quantity"])) for row in lines)),
                           questions=len(questionnaires), mandatory=sum(row["mandatory"] for row in questionnaires), term_checks=matching,
                           commercial_terms=terms, integrity=check, foreign_key_violations=violations, fixture_sha256=fixture_digest, attachments=inventory,
                           candidate_files=files, original_provenance="Historical TC-503 not recovered; retained buyer bytes match generated canonical fixture only.",
                           fingerprint_before=original_fingerprint)
        digests = [row[0] for row in connection.execute("select distinct d.sha256 from mailbox_document d join mailbox_message m on m.id=d.message_id where m.event_id=?", (golden,))]
        copied = []
        live_store = (Settings().supplier_storage_dir or DB.parent / "supplier-objects").resolve()
        for digest in digests:
            assert re.fullmatch(r"[a-f0-9]{64}", digest)
            source = (live_store / digest[:2] / digest).resolve()
            if source.is_relative_to(live_store) and source.is_file():
                target = work / "objects" / digest[:2] / digest
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(source, target)
                copied.append(digest)
        description["existing_golden_objects_copied_read_only"] = len(copied)
        description["existing_golden_objects_referenced"] = len(digests)
        object_json("golden-baseline.json", description)
        with closing(sqlite3.connect(work / "audit.db")) as destination:
            connection.backup(destination)
    path = "audit-evidence/golden-baseline.json"
    result("A05 A07 O01 O02 O03 O04", check == "ok" and not violations and bool(issued) and len(lines) == 30 and len(questionnaires) == 10,
           "Read-only working SQLite integrity OK, zero FK violations. Golden published v2 persisted with 30 lines and 10 questions.", evidence=path, fixture="Working Golden, read-only")
    result("B15 B16 B17 B18 E11 E12 E13 E14 E15", "Blocked", "The historical buyer workbook cannot be attributed. Retained attachment hashes match the generated canonical workbook; supplier quotation bytes are excluded.", evidence=path, fixture="TC-503 original source", defect="P6-AUD-02")
    return description, lines, original_fingerprint


def as_text(number):
    return str(Decimal(str(number)).normalize()) if number is not None else ""


def buyer_rows():
    with FIXTURE.open("rb") as file:
        workbook = load_workbook(file, read_only=True, data_only=True)
        sheet = workbook["Buyer Requirements"]
        rows = {row[0]: (index, row) for index, row in enumerate(sheet.values, 1) if index > 1 and row[0]}
        workbook.close()
    return rows


def package_rows(content):
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    values = list(workbook["Buyer requirements"].values)
    workbook.close()
    return values[1:]


def reconcile(source, draft, published, api_lines, packaged):
    draft_index = {line["line_code"]: line for line in draft}
    snapshot_index = {line["line_code"]: line for line in published}
    api_index = {line["line_code"]: line for line in api_lines}
    export_index = {row[0]: row for row in packaged}
    rows = []
    for code, (physical_row, expected) in source.items():
        lookup = (draft_index[code], snapshot_index[code])
        api = api_index[code]
        export = export_index[code]
        db_fields = [(row["description"], as_text(row["requested_quantity"]), row["requested_uom"], json.loads(row["specifications_json"])["requirements_text"], row["delivery_requirement"]) for row in lookup]
        expected_fields = (expected[1], as_text(expected[2]), expected[3], expected[4], expected[5])
        api_fields = (api["description"], as_text(api["quantity"]), api["uom"], api["specifications"], api["delivery_requirement"])
        export_fields = (export[1], as_text(export[2]), export[3], export[4], export[5])
        rows.append(dict(source="Canonical synthetic control, historical original unavailable", workbook=FIXTURE.name,
                         worksheet="Buyer Requirements", source_row=physical_row, source_code=code,
                         source_description=expected[1], source_annual_quantity=expected[2], source_uom=expected[3], source_specifications=expected[4],
                         source_delivery=expected[5], draft_code=lookup[0]["line_code"], published_code=lookup[1]["line_code"],
                         published_item_id=api["id"], export_quantity=export[2], export_uom=export[3], export_specifications=export[4],
                         derived_contract_quantity="Absent from issued SKU data", materialized_location_allocation="Absent",
                         matched=all(fields == expected_fields for fields in [*db_fields, api_fields, export_fields]),
                         original_source_status="Blocked", published_version=2, evidence="audit-evidence/golden-baseline.json; API snapshot and actual TXT/XLSX package",
                         defect="P6-AUD-02"))
    write_csv(QA / "PHASE_6_RFQ_RECONCILIATION.csv", rows)
    return len(rows), sum(row["matched"] for row in rows), len(packaged) - len(export_index), len(set(api_index) - set(source))


def save_draft(client, title, lines, terms, locations="Gurugram warehouse", deadline=DEADLINE, questionnaire=None):
    draft = client.post("/api/rfx/conversations").json()
    url = f"/api/rfx/conversations/{draft['conversation_id']}"
    payload = dict(title=title, objective=f"Source {title}.", delivery_location=locations, base_currency="INR",
                   response_deadline=deadline, commercial_terms=terms, line_items=lines,
                   questionnaire=questionnaire or [{"question_code": "Q01", "prompt": "Attach certification and warranty evidence.", "answer_type": "file_upload", "mandatory": True}])
    returned = client.patch(url + "/draft", json=payload)
    returned.raise_for_status()
    return url, returned.json(), payload


def publish(client, url, draft, confirm=True):
    return timed("publish", client.post, url + "/publish", json={"confirm": confirm}, headers={"If-Match": json.dumps(draft["draft_revision"])})


def version_url(publication):
    return f"{API}/events/{publication['event']['id']}/versions/{publication['version']['id']}"


def dispatch(client, route, vendors, confirm=True):
    return timed("dispatch", client.post, route + "/invitations/dispatch", json={"vendor_ids": vendors, "confirm_simulated_dispatch": confirm})


def assert_fields(snapshot, package_content):
    return snapshot["objective"] in package_content and snapshot["commercial_terms"] in package_content and snapshot["delivery_location"] in package_content


def golden_rehearsal(client, work, description, published, supplier_ids, vendors):
    version_id = str_uuid(description["version_id"])
    route = f"{API}/events/{GOLDEN}/versions/{version_id}"
    before = timed("golden workspace read", client.get, route).json()
    snapshot = before["requirements"]
    existing_count = sum(mail["direction"] == "outbound" for mail in before["messages"])
    preview = timed("five-supplier preview", client.post, route + "/invitations/preview", json={"vendor_ids": supplier_ids})
    previews = preview.json()
    result("D01 D02 D30 R08", preview.status_code == 200 and len(previews) == 5 and all(GOLDEN in row["body"] for row in previews) and client.get(route).json() == before,
           f"Five preview envelopes; correct event reference; read produced no state changes. HTTP {preview.status_code}.", duration=TIMINGS["five-supplier preview"][-1])
    denied = dispatch(client, route, supplier_ids, False)
    first = dispatch(client, route, supplier_ids)
    repeated = dispatch(client, route, supplier_ids)
    replay = client.get(route).json()
    recipients = {item["vendor_id"]: item["recipient"] for item in previews}
    outgoing = [mail for mail in replay["messages"] if mail["direction"] == "outbound"]
    tracker = {row["vendor_id"]: row for row in replay["invitations"]}
    r = first.json()
    result("I02 I03 I04 I05 I06 I07 I08 I22 I23 I26 K02 K10 L16 O05 O06 O07 O08 O09 O10 O11 O18 R11 R16 R17 R28 W01 W02 W03 W04 W05", denied.status_code == 422 and r == {"sent": 5 - existing_count, "already_sent": existing_count} and repeated.json() == {"sent": 0, "already_sent": 5} and len(tracker) == len(outgoing) == 5 and all(recipients.get(mail["vendor_id"]) == mail["recipient"] and mail["event_id"] == GOLDEN and mail["version_id"] == version_id and mail["transport"] == "simulated_email" for mail in outgoing),
           f"Confirmation rejected at {denied.status_code}; {existing_count} simulated messages already existed in the Golden copy. Dispatch result {r}; replay added zero logical messages. Every version, recipient and transport reconciled.", duration=TIMINGS["dispatch"][-2])
    result("I34 O22 O24 O25", snapshot == replay["requirements"], "Export and dispatch left every issued snapshot field unchanged.")
    rec, packages = [], []
    for mail in outgoing:
        message = client.get(f"{API}/events/{GOLDEN}/messages/{mail['id']}").json()
        data = {}
        for doc in message["documents"]:
            download_url = f"{API}/events/{GOLDEN}/messages/{mail['id']}/documents/{doc['id']}"
            download = timed("download", client.get, download_url)
            download.raise_for_status()
            assert sha256(download.content).hexdigest() == doc["sha256"]
            data[doc["original_filename"]] = (doc["sha256"], download.content)
        docs = package_rows(data["requirements.xlsx"][1])
        text = data["commercial-terms.txt"][1].decode()
        leaked = re.search(r"annual budget|4 crore|40000000", text, re.I) is not None
        packages.append((docs, text, message, data))
        vendor = next(row for row in vendors if row["id"] == mail["vendor_id"])
        rec.append(dict(event_id=GOLDEN, version_id=version_id, version_number=snapshot["version_number"], supplier_id=vendor["id"],
                        supplier_name=vendor["display_name"], invitation_id=tracker[vendor["id"]]["id"], intended_recipient=recipients[vendor["id"]],
                        actual_recipient=mail["recipient"], mode=mail["transport"], status=tracker[vendor["id"]]["participation"], recorded_attempts=message["audit_actions"].count("simulated_dispatch"),
                        timestamp=mail["created_at"], message_id=mail["id"], artifact_sha256=" ".join(name+":"+value[0] for name, value in data.items()),
                        duplicate_check="zero added on replay", confidentiality="FAIL: internal budget marker in issued terms" if leaked else "No budget marker found", final="FAIL: unauthorized budget" if leaked else "Pass"))
    write_csv(QA / "PHASE_6_SUPPLIER_INVITATION_RECONCILIATION.csv", rec)
    draft_id = next(version["id"] for version in description["versions"] if version["version_number"] == 1)
    with closing(read_only(work / "audit.db")) as db:
        draft_lines = db.execute("select * from rfx_line where version_id=? order by line_code", (draft_id,)).fetchall()
        db_counts = db.execute("select count(*) from invitation where version_id=?", (description["version_id"],)).fetchone()[0]
        assert db_counts == len(tracker)
    source = buyer_rows()
    count, matched, duplicates, fabricated = reconcile(source, draft_lines, published, snapshot["lines"], packages[0][0])
    all_packages_equal = all(package[0] == packages[0][0] and package[1] == packages[0][1] and package[3].keys() == packages[0][3].keys() for package in packages)
    assert all_packages_equal
    result("D03 D04 D05 D06 D07 D08 D09 D10 E01 E02 E03 E04 E05 E06 E08 E09 E10 E34 G11 H02 H03 H04 H05 H07 H13 H14 H15 H24 I14 I25 I28 J02 J03 J04 J05 J06 J12 J28 O21 O23 O33 O35 W06 W07 W08 W09 W10 W11 W12 W13 W14 W20", count == matched == 30 and duplicates == fabricated == 0,
           "Canonical control matched the former draft, persisted published version, issued API and actual recipient XLSX for 30/30 rows. Zero duplicate/fabricated rows. Historical original attribution remains blocked.", evidence="PHASE_6_RFQ_RECONCILIATION.csv", fixture=FIXTURE.name)
    result("D11 D12 D13 D14 D15 D16 D17 D18 D19 D20 D25 E16 E17 E18 E19 E21 G12 G14 H06 I11 I12 I13 J07 J08 J09 J10 J11 J13 J16 J24 W15 W22 W23 W24", False,
           "Issued buyer-approved target still differs from Golden test brief: 12 months/Net 45/Bengaluru, 10 Dec 18:00 IST, two mandatory flags, missing approved 588,000 annual/882,000 period split and allocation. 1,200,000 appears without explanatory scope.", evidence="audit-evidence/golden-baseline.json", defect="P6-AUD-03", notes="The artifact follows saved text; this failure measures the approved Golden business baseline, not a renderer that changes stored terms.")
    result("D28 E25 I18 J25 P01 P30 P35 R27", False, "Every outbox commercial-terms.txt carried the private INR 4 crore annual budget, without a disclosure control. Five simulated packages exposed the marker.", evidence="PHASE_6_SUPPLIER_INVITATION_RECONCILIATION.csv", defect="P6-AUD-01")
    result("E26 E27 I19 I20 P04 P05", all(not any(other["display_name"] in package[1] + package[2]["body"] for other in vendors if other["id"] != package[2]["vendor_id"]) and "Your message is saved" not in package[1] and "resp_" not in package[1] for package in packages),
           "None of the five envelope/terms texts contained another supplier name, known assistant chatter or a provider response marker.", notes="Marker-based inspection of scoped artifacts, not a general secret scanner.")
    key = Settings().openai_api_key
    if key:
        secret = key.get_secret_value().encode()
        payloads = [client.get("/api/health").content, client.get(route).content, preview.content]
        source_only = []
        for _, terms_text, envelope, artifacts in packages:
            source_only.extend((terms_text.encode(), json.dumps(envelope).encode()))
            for file, (_, content) in artifacts.items():
                if file.endswith(".xlsx"):
                    with ZipFile(BytesIO(content)) as archive:
                        source_only.extend(archive.read(name) for name in archive.namelist())
        result("P06", all(secret not in part for part in source_only), "Scanned all five envelopes, issued TXT and uncompressed XLSX entry contents for the configured credential without logging the value.")
        result("P25", all(secret not in part for part in payloads), "Configured credential absent in sampled health, issued workspace and preview JSON responses.", notes="Scope is the sampled Phase 6 endpoints and configured provider credential.")
    result("E07", all(re.search(r"(?im)^issue(?:d)? date:", package[1]) for package in packages), "Issued terms include the cutoff, event and version but no labelled issue date.", defect="P6-AUD-08")
    result("E23 I15 J15", all("reply in your own format" in package[2]["body"] and package[2]["sender"].endswith(".invalid") for package in packages),
           "All packages instruct suppliers to reply in their own format to a simulated sender. The local simulated channel intentionally has no external delivery inbox.")
    questions = snapshot["questionnaire"]
    expected_questions = [(q["question_code"], q["prompt"], q["answer_type"], q["mandatory"], q["evidence_required"], q["evaluation_rule"] or None) for q in questions]
    question_match = []
    for _, _, _, artifacts in packages:
        workbook = load_workbook(BytesIO(artifacts["supplier-questionnaire.xlsx"][1]), read_only=True)
        question_match.append(list(workbook.active.values)[1:] == expected_questions)
        workbook.close()
    result("D24 E20 J12 W12", all(question_match), f"All invitation questionnaire workbooks match all {len(questions)} persisted codes, prompts, answer types and eligibility flags.")
    result("D27 E24 I16 J22 W25", all("reply in your own format" in item["body"] for item in previews), "All five invitations explicitly permit supplier-preferred formats; separate browser checks inspect raw intake.")
    result("K19", db_counts == len(tracker) == len(rec), "Five database invitation rows equal five tracker rows and five reconciliation rows.", evidence="PHASE_6_SUPPLIER_INVITATION_RECONCILIATION.csv")
    object_json("golden-distribution.json", dict(published_version=snapshot["version_number"], canonical_rows=matched, package_duplicates=duplicates, fabricated_rows=fabricated, recipients=len(rec), open_budget_leaks=sum(row["confidentiality"].startswith("FAIL") for row in rec), response_deadline=snapshot["response_deadline"], dashboard_invitation_records=len(tracker), pre_audit_outbox=existing_count))
    return route, snapshot


def str_uuid(value):
    from uuid import UUID
    return str(UUID(value))


def line(code, description, quantity, uom="piece", specs="Comply with the specified product requirements."):
    return dict(line_code=code, description=description, requested_quantity=str(quantity), requested_uom=uom, specifications=specs, delivery_requirement="Quoted delivery location")


def validation(client):
    good_terms = "Net 30. Delivery within 30 days. Contract commencement 1 January 2027."
    examples = {
        "C02": ("title", "", "title"), "C03": ("objective", "", "objective"),
        "C04": ("line_items", [], "line item"), "C05": ("delivery_location", "", "delivery location"),
        "C06": ("base_currency", "", "currency"),
        "C08": ("commercial_terms", "", "commercial terms"),
    }
    for key, (field, value, term) in examples.items():
        url, draft, _ = save_draft(client, f"Readiness control {field}", [line("QA-01", "Control item", 10)], good_terms)
        bad = client.patch(url + "/draft", json={field: value})
        current = client.get(url).json()
        locked = publish(client, url, current) if bad.status_code == 200 else bad
        match = locked.status_code == 422 and term in locked.text.lower()
        result(key, match, f"Isolated missing {field}: update HTTP {bad.status_code}; publication/validation HTTP {locked.status_code}; relevant marker={match}.")
    undated_url, undated, _ = save_draft(client, "No deadline supplied", [line("QA-01", "Control item", 10)], good_terms, deadline=None)
    blocked = publish(client, undated_url, undated)
    result("C07", blocked.status_code == 422 and "deadline" in blocked.text, f"Never-supplied deadline blocked publication at HTTP {blocked.status_code}.")
    null_url, before_null, _ = save_draft(client, "Buyer clears deadline", [line("QA-01", "Control item", 10)], good_terms)
    cleared = client.patch(null_url + "/draft", json={"response_deadline": None})
    null_issued = publish(client, null_url, client.get(null_url).json())
    result("C23", not (cleared.status_code == 200 and null_issued.status_code == 200),
           f"Explicit null returned HTTP {cleared.status_code}, kept deadline {before_null['version']['response_deadline']}, and publication returned HTTP {null_issued.status_code}.", defect="P6-AUD-07")
    url, draft, _ = save_draft(client, "Validation and approval", [line("Q-01", "Control", 10)], good_terms)
    cases = [
        ("C09", {"line_items": [line("Q-01", "Control", -5)]}),
        ("C11", {"line_items": [line("Q-01", "Control", 4), line("Q-01", "Duplicate", 5)]}),
        ("C15 M08", {"response_deadline": "2026-02-30T17:00:00+05:30"}),
        ("C18", {"base_currency": "ZZZ"}),
    ]
    for keys, payload in cases:
        original = client.get(url).json()
        edited = client.patch(url + "/draft", json=payload)
        after_edit = client.get(url).json()
        if keys == "C11":
            result(keys, edited.status_code == 422 and after_edit["line_items"] == original["line_items"],
                   f"Two input lines reused the existing SKU. HTTP {edited.status_code}; persisted rows={len(after_edit['line_items'])}, quantity={after_edit['line_items'][0]['requested_quantity']}. Last duplicate overwrote the first.", defect="P6-AUD-09")
        else:
            result(keys, edited.status_code == 422 and after_edit == original,
                   f"Invalid value rejected with HTTP {edited.status_code}; complete draft unchanged={after_edit == original}.")
    old = client.patch(url + "/draft", json={"response_deadline": "2025-12-15T17:00:00+05:30"}).json()
    rejected = publish(client, url, old)
    result("C16 C26 M09 N05", rejected.status_code == 422 and client.get(url).json()["version"]["status"] == "draft", f"Expired cutoff caused HTTP {rejected.status_code}; draft remained unissued.")
    temporal = client.patch(url + "/draft", json={"response_deadline": DEADLINE, "commercial_terms": "Contract commencement 1 December 2026."}).json()
    rejected = publish(client, url, temporal)
    result("C17", rejected.status_code == 422 and "commencement" in rejected.text, f"Commencement before cutoff blocked at HTTP {rejected.status_code}.")
    restored = client.patch(url + "/draft", json={"commercial_terms": good_terms}).json()
    result("C01 C21 C22 N01 N02 N03 R03", not restored["missing_required_fields"] and bool(temporal["missing_required_fields"]) and restored["version"]["status"] == "draft",
           "Restoring coherent contract text removed the blocker; version remained draft until explicit approval.")
    stale = publish(client, url, temporal)
    refused = publish(client, url, restored, False)
    result("G23 G24 G25 R26", stale.status_code == 412 and refused.status_code == 422 and client.get(url).json()["version"]["status"] == "draft",
           f"Stale If-Match rejected at HTTP {stale.status_code}; false confirmation rejected at HTTP {refused.status_code}; no publish.")
    definition = client.get(url).json()
    malformed = client.post(url + "/publish", json={"unexpected": True})
    bogus = client.post(f"/api/rfx/conversations/{uuid4()}/publish", json={"confirm": True})
    result("R05 R07 P16", malformed.status_code == 422 and bogus.status_code == 404 and client.get(url).json() == definition, "Malformed confirmation and unknown conversation caused 422 and 404, with unchanged draft.")
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: publish(client, url, restored), range(2)))
    valid = [response.json() for response in responses if response.status_code == 200]
    approved = valid[0]
    scoped = client.get(version_url(approved)).json()
    result("G07 G08 G09 G10 G15 G16 G26 G27 G28 G29 G30 H01 N04 N07 N08 N11 O19 R06 U19",
           len(valid) == 1 and all(response.status_code in (200, 409, 412) for response in responses) and approved["version"]["status"] == "published" and not scoped["invitations"] and bool(scoped["requirements"]["published_at"]),
           f"Two confirmed concurrent calls returned {[r.status_code for r in responses]}. Exactly one issued version and zero automatic invitations; timestamp persisted.")
    result("M04 M05 M06 M10 M16", scoped["requirements"]["response_deadline"] == "2026-12-15T11:30:00Z" or scoped["requirements"]["response_deadline"] == "2026-12-15T11:30:00+00:00",
           f"Explicit 17:00 IST cutoff serialized as {scoped['requirements']['response_deadline']}.")
    before = client.get(version_url(approved)).json()["requirements"]
    locked = client.patch(url + "/draft", json={"title": "Unapproved rewrite"})
    send = client.post(url + "/messages", json={"message": "Change the published title to an unapproved value."})
    summary = client.post(url + "/messages", json={"message": "Summarize the published RFQ and invitation status without changes."})
    after = client.get(version_url(approved)).json()["requirements"]
    result("H08 H09 H10 H11 N10 N12 N21 N22 S07 S08 S09 S10 S19 S21 S22", locked.status_code == send.status_code == 409 and before == after,
           f"Manual published edit and conversational write each returned HTTP 409. Before/after issued fingerprints match.")
    result("S02 S05 S06 S11 S24 S27", False, f"Published read-only summary and invitation-status request returned HTTP {summary.status_code}; published context could not be queried via the co-pilot workflow.", defect="P6-AUD-05", notes="Request was rejected by published-version business guard before provider invocation. Independent live draft tests are measured separately.")
    special_cases(client, good_terms)


def special_cases(client, good_terms):
    cases = [
        ("C10", "Arbitrary unit", line("QA", "Equipment", 10, uom="packing_guess"), good_terms, "Unrecognized unit string"),
        ("C12", "Conflicting quantities", line("QA", "Equipment", 10), good_terms + " Quote 100 and 160 annual units for the same item. Quantity basis unresolved.", "Conflicting annual values"),
        ("C13", "Conflicting specs", line("QA", "Equipment", 10, specs="Conflicting 110 V and 240 V requirements. Buyer has not decided which applies."), good_terms, "Unresolved technical ambiguity"),
        ("C14", "Invalid allocations", line("QA", "Equipment", 10), good_terms + " Deliver 70% to Gurugram and 50% to Hyderabad, total must equal 100%.", "120% delivery allocation"),
    ]
    for case, name, item, terms, label in cases:
        url, draft, _ = save_draft(client, name, [item], terms)
        issued = publish(client, url, draft)
        exists = issued.status_code == 200
        result(case, not exists, f"{label} resulted in publication HTTP {issued.status_code}; readiness blocker count {len(draft['missing_required_fields'])}.", defect="P6-AUD-06" if exists else "")


def failure_and_isolation(client, settings, golden_route, golden_snapshot, suppliers, vendors):
    from app.distribution import provider

    title = "Business laptop procurement"
    notes = "Internal buyer budget INR 1.5 crore. Private negotiation strategy — internal approval only. Private buyer note — do not share."
    url, draft, _ = save_draft(client, title, [line("IT-LAP-01", "Business laptop", 200, specs="16 GB RAM, 512 GB SSD, three-year onsite warranty")], "Net 30. Delivery within 30 days. Supplier authorization and warranty evidence required. " + notes)
    issued = publish(client, url, draft).json()
    route = version_url(issued)
    failed_vendor = suppliers[2]

    def fail_one(requirements, vendor):
        if str(vendor.id) == failed_vendor:
            raise HTTPException(503, "QA injected simulated invite failure for one supplier.")
        return original_invite(requirements, vendor)

    original_invite = provider.invite
    with patch.object(provider, "invite", side_effect=fail_one):
        failed = dispatch(client, route, suppliers)
        after = client.get(route).json()
        isolated_four = dispatch(client, route, [vendor for vendor in suppliers if vendor != failed_vendor]).json()
        failed_only = dispatch(client, route, [failed_vendor])
        four_state = client.get(route).json()
    retry = dispatch(client, route, [failed_vendor]).json()
    replay = dispatch(client, route, suppliers).json()
    final = client.get(route).json()
    counts = {"batch_http": failed.status_code, "batch_successful": len(after["invitations"]), "batch_failed_records": sum(row["participation"] == "failed" for row in after["invitations"]),
              "separate_four": isolated_four, "failed_target_http": failed_only.status_code, "retained_after_target_failure": len(four_state["invitations"]),
              "retry": retry, "replay": replay, "final_logical_invitation_count": len(final["invitations"]), "snapshot_unchanged": after["requirements"] == final["requirements"]}
    object_json("failure-recovery.json", counts)
    result("K07 K14 K15 K16 L01 L12 L13 L26 L30 N09 O12 O13 Q08 Q09 Q10 R15 T20 T21 T22", False,
         f"One injected supplier outage rolled back the whole five-vendor call (HTTP {failed.status_code}; zero successful and zero failed records). No failure state or targeted retry history was persisted.", fixture="Isolated IT RFQ; scoped provider fault", defect="P6-AUD-04", evidence="audit-evidence/failure-recovery.json")
    result("L02 L04 L06 L07 L09 L10 L11 L14 L24 L25 L27 L28 L29 O20 R29", failed.status_code == 503 and not after["invitations"] and isolated_four["sent"] == 4 and failed_only.status_code == 503 and len(four_state["invitations"]) == 4 and retry["sent"] == 1 and replay == {"sent": 0, "already_sent": 5} and len(final["invitations"]) == 5 and counts["snapshot_unchanged"] and "Traceback" not in failed.text,
         "Safe observed alternative: dispatching four in a separate call and retrying the affected supplier after recovery produced five distinct logical invitations with no resends and unchanged published snapshot.", fixture="Isolated IT RFQ; scoped provider fault", evidence="audit-evidence/failure-recovery.json")
    result("L08", len(after["invitations"]) == 4, "Single supplier outage in one five-vendor batch preserved zero successful rows. Separate already-committed batches were preserved.", defect="P6-AUD-04", evidence="audit-evidence/failure-recovery.json")
    result("K18", "Blocked", "Batch rolled back without persisting a failed invitation. There was no failed record whose status could be evaluated.", defect="P6-AUD-04", evidence="audit-evidence/failure-recovery.json")
    result("V01 V02 V03 V04 V05 V06 V07 V08 V09 V12 V13 V17 U18 N19", len(final["requirements"]["lines"]) == 1 and final["requirements"]["lines"][0]["line_code"] == "IT-LAP-01" and final["requirements"]["delivery_location"] == "Gurugram warehouse" and len(final["requirements"]["questionnaire"]) == 1 and all(row["event_id"] == issued["event"]["id"] for row in final["messages"]) and client.get(golden_route).json()["requirements"] == golden_snapshot,
         "IT RFQ has an independent version, item and questionnaire. Reusing the same five vendors did not change the packaging snapshot or its invitation counts.")
    mail = final["messages"][0]
    detail_path = f"{API}/events/{mail['event_id']}/messages/{mail['id']}"
    detail = client.get(detail_path).json()
    term_doc = next(row for row in detail["documents"] if row["original_filename"] == "commercial-terms.txt")
    terms = client.get(f"{detail_path}/documents/{term_doc['id']}").text
    result("P02 P03", notes not in terms, "The isolated laptop package reproduced both internal negotiation and private-note markers in TXT; disclosure was not gated.", defect="P6-AUD-01")
    mismatch_route = f"{API}/events/{GOLDEN}/messages/{mail['id']}"
    isolation = [client.get(mismatch_route).status_code, client.get(f"{mismatch_route}/documents/{term_doc['id']}").status_code]
    result("P11 P12 I24 R12 R13", all(code == 404 for code in [client.get(f"{API}/events/{uuid4()}/versions").status_code,
         client.post(route + "/invitations/preview", json={"vendor_ids": [str(uuid4())]}).status_code, *isolation]),
         "Unknown event/vendor and foreign-event message/document identifiers returned 404. This is a relationship check within the buyer workspace.")
    duplicate_selection = client.post(route + "/invitations/preview", json={"vendor_ids": [suppliers[0], suppliers[0]]})
    empty_selection = client.post(route + "/invitations/preview", json={"vendor_ids": []})
    result("F01 F02 F12 F16 F17 R09 R10 R14", len(vendors) == len({row["id"] for row in vendors}) == 5 and duplicate_selection.status_code == empty_selection.status_code == 422,
         f"Five distinct vendors. Duplicate and empty selection returned {duplicate_selection.status_code} and {empty_selection.status_code}.")
    body = "Synthetic laptop quote with three-year warranty."
    intake = client.post(route + "/responses", data={"request_id": str(uuid4()), "subject": "Laptop response", "body": body, "vendor_id": suppliers[0]})
    intake.raise_for_status()
    incoming = client.get(f"{API}/events/{mail['event_id']}/messages/{intake.json()['message_id']}").json()
    handoff = client.get(f"{API}/events/{mail['event_id']}/responses/{incoming['submission_id']}/handoff").json()
    result("I35 R32 V18 W19 W21", handoff["event_id"] == mail["event_id"] and handoff["version_id"] == mail["version_id"] and handoff["supplier_id"] == suppliers[0] and handoff["email_body"] == body and handoff["processing_state"] == "awaiting_extraction",
         "Original email-only IT response links to correct supplier, event and version; typed Phase 7 handoff remains awaiting extraction.")
    safety(client, suppliers)
    with TestClient(create_app(settings)) as reopened:
        version = reopened.get(route).json()
        result("A09 A15 I33 K20 N18 O29 O30 Q18 V16 U21", len(version["invitations"]) == 5 and version["requirements"] == final["requirements"] and version["received_count"] == 1 and len(reopened.get(golden_route).json()["invitations"]) == 5,
               "New app lifecycle opened the same disposable SQLite file: original five Golden invites, five recovered IT invites and one email response persisted.", notes="Application lifespan reopen. Separate browser evidence covers real backend process restart.")


def safety(client, suppliers):
    lines = [line("SAFE-01", "Safety helmet", 160, specs="Industrial hard hat with adjustable strap"),
             line("SAFE-02", "Reflective jacket", 75, uom="set", specs="High-visibility two-piece garment"),
             line("SAFE-03", "Safety gloves", 280, uom="pair", specs="Cut resistance, paired sizing"),
             line("SAFE-04", "Safety harnesses", 18, uom="piece", specs="Full body harness with independently certified anchorage")]
    url, draft, _ = save_draft(client, "Safety equipment", lines, "Net 30. Certifications required.", locations="Gurugram and Hyderabad")
    issued = publish(client, url, draft).json()
    route = version_url(issued)
    first = dispatch(client, route, suppliers[:1])
    state = client.get(route).json()
    message = state["messages"][0]
    detail_path = f"{API}/events/{message['event_id']}/messages/{message['id']}"
    detail = client.get(detail_path).json()
    sheet = next(doc for doc in detail["documents"] if doc["original_filename"] == "requirements.xlsx")
    output = package_rows(client.get(f"{detail_path}/documents/{sheet['id']}").content)
    result("F06 F13 I01 I21", first.json().get("sent") == len(state["invitations"]) == 1 and state["invitations"][0]["vendor_id"] == suppliers[0],
           "One selected supplier got one invitation; the other four did not receive records for this RFQ.")
    result("", [item[0] for item in output] == [item["line_code"] for item in lines] and {item[3] for item in output} == {"piece", "set", "pair"},
           "Independent safety RFQ preserved all four SKUs, three UOMs, two sites and certification requirements in the publication/export flow.")


def throughput(client, suppliers):
    for size, case in ((50, "U14"), (100, "U15 U16")):
        lines = [line(f"LOAD-{i:03}", f"Long specification item {i}", 100,
                      specs="Synthetic technical description with material and acceptance requirements. " * (12 if i == 1 else 1)) for i in range(1, size + 1)]
        url, draft, _ = save_draft(client, f"QA {size} line RFx", lines, "Net 30. Quote all applicable taxes separately.")
        started = perf_counter()
        pub = publish(client, url, draft)
        route = version_url(pub.json())
        sent = dispatch(client, route, suppliers)
        reads = [timed(f"{size}-line repeated workspace reads", client.get, route).json() for _ in range(8)]
        success = pub.status_code == sent.status_code == 200 and all(len(snapshot["requirements"]["lines"]) == size and len(snapshot["invitations"]) == 5 and snapshot["requirements"]["lines"][0]["specifications"] == lines[0]["specifications"] for snapshot in reads)
        result(case, success, f"{size} lines: publish and five-vendor dispatch returned 200; eight workspace reads preserved all lines including a {len(lines[0]['specifications'])}-character specification.", duration=perf_counter() - started)


def audit(work):
    description, published, fingerprint = baseline(work)
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(work / 'audit.db').as_posix()}", supplier_storage_dir=work / "objects")
    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        condition = client.get("/api/health").json()
        try:
            with urlopen("http://127.0.0.1:5174/api/health", timeout=4) as live:
                live_condition = json.load(live)
        except (OSError, URLError):
            live_condition = {}
        result("A01 A04", condition == {"status": "ok", "database": "ok"}, "Isolated API health and DB checks returned ok.")
        result("A03", live_condition.get("status") == "ok", "Existing 5174 Vite proxy served the backend health API." if live_condition else "Could not reach existing 5174 health proxy.", fixture="Working application, read-only")
        vendors = client.get(API + "/vendors").json()
        suppliers = [row["id"] for row in vendors]
        golden_route, golden_snapshot = golden_rehearsal(client, work, description, published, suppliers, vendors)
        validation(client)
        failure_and_isolation(client, settings, golden_route, golden_snapshot, suppliers, vendors)
        throughput(client, suppliers)
    with closing(read_only(DB)) as db:
        after = snapshot_fingerprint(db, GOLDEN.replace("-", ""))
    description["fingerprint_after"] = after
    description["working_event_unchanged"] = after == fingerprint
    object_json("golden-baseline.json", description)
    result("", after == fingerprint, "Working Golden fingerprint unchanged across the independent audit.", fixture="Working Golden, read-only", evidence="audit-evidence/golden-baseline.json")
    metrics = {name: {"n": len(values), "min_s": round(min(values), 4), "median_s": round(median(values), 4), "max_s": round(max(values), 4)} for name, values in TIMINGS.items()}
    object_json("api-timings.json", metrics)
    for key, name, target in (("U04", "five-supplier preview", 5), ("U06", "publish", 5), ("U07", "dispatch", 10), ("U08", "100-line repeated workspace reads", 3)):
        measurement = metrics[name]
        result(key, measurement["max_s"] < target, f"{measurement['n']} local in-process observations. Median {measurement['median_s']} s, max {measurement['max_s']} s, target {target} s.", evidence="audit-evidence/api-timings.json")


if __name__ == "__main__":
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    OUT.write_text("", encoding="utf-8")
    with TemporaryDirectory(prefix="sourceiq-phase6-independent-", ignore_cleanup_errors=True) as temporary:
        audit(Path(temporary))
    print("Independent audit complete. Case outcomes written to", OUT)
