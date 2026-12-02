"""Independent deterministic, contract and fault checks against the checked-out SourceIQ application."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from qa_common import BUYER, SUPPLIER, Recorder, attachment, csv_bytes, draft_url, make_book, reconcile, send, substantive, upload

from fastapi.testclient import TestClient
from httpx import Request, Response
from openai import APIConnectionError, APITimeoutError, AuthenticationError, InternalServerError, RateLimitError
from sqlalchemy import event, text
from sqlmodel import Session
from app.config import Settings
from app.main import create_app
from app.models import RFxConversation, RFxLine, RFxVersion

fixture_line = {"line_code": "QA-01", "description": "Protective carton", "specifications": "5-ply", "requested_quantity": "25", "requested_uom": "pieces"}
base_patch = {
    "title": "QA packaging", "objective": "Buy synthetic corrugated packaging",
    "delivery_location": "Gurugram, Bhiwandi and Bengaluru",
    "response_deadline": "2026-12-10T18:00:00+05:30", "base_currency": "INR",
    "commercial_terms": "12 months commencing 2027-01-01. Net 45. Freight and GST separate.",
    "line_items": [fixture_line],
    "questionnaire": [{"question_code": "DOC", "prompt": "Please provide your quality report.", "mandatory": True}],
}


def layout(sheet=1, row=1, **kwargs):
    return {"sheet_id": sheet, "header_row": row, "item_code": 1, "description": 2, "quantity": 3,
            "uom": 4, "specifications": [5], "delivery_requirement": None, "review_reason": None, **kwargs}


def mapping_response(layouts=None, status="completed", content=None):
    import json
    return SimpleNamespace(status=status, id=None,
                           incomplete_details=SimpleNamespace(reason="max_output_tokens") if status == "incomplete" else None,
                           output_text=content if content is not None else json.dumps({"sheets": layouts if layouts is not None else [layout()]}))


def apply_mapping(client, url, content, shots=None, name="qa.xlsx"):
    provider = SimpleNamespace(responses=SimpleNamespace(create=lambda **_: shots or mapping_response()))
    t = perf_counter()
    with patch("app.rfx_copilot._client", return_value=provider):
        response = upload(client, url, content, name)
    return response, response.json(), round(perf_counter() - t, 3)


def patched(client, url, **changes):
    start = perf_counter()
    response = client.patch(f"{url}/draft", json=changes)
    return response, response.json(), round(perf_counter() - start, 3)


def seed(client):
    url = draft_url(client)
    response, doc, _ = patched(client, url, **base_patch)
    response.raise_for_status()
    return url, doc


def ids_and_codes():
    with TemporaryDirectory(prefix="sourceiq-phase5-api-") as work:
        s = Settings(database_url=f"sqlite:///{Path(work,'audit.db').as_posix()}")
        app = create_app(s)
        with TestClient(app, raise_server_exceptions=False) as client:
            run(client, app, s)


def run(c, app, settings):
    url = draft_url(c)
    before = c.get(url).json()
    api.check("A03 L01 L18", c.get("/api/health").json() == {"status": "ok", "database": "ok"} and before["version"]["status"] == "draft",
              "HTTP health succeeded and the fresh draft is readable")
    update, current, elapsed = patched(c, url, **base_patch)
    api.check("C01 C02 C07 C09 C10 L02 L03", update.status_code == 200 and current["event"]["title"] == base_patch["title"]
              and current["event"]["objective"] == base_patch["objective"]
              and current["event"]["delivery_location"] == base_patch["delivery_location"]
              and current["version"]["base_currency"] == "INR"
              and current["version"]["commercial_terms"] == base_patch["commercial_terms"]
              and current["questionnaire"][0]["mandatory"],
              "Exact direct PATCH scope, currency, locations, terms and mandatory question verified", elapsed=elapsed,
              data=substantive(current), method="API PATCH (also evaluated live where listed)")
    with Session(app.state.engine) as db:
        from uuid import UUID
        persisted = db.get(RFxVersion, UUID(current["version"]["id"]))
        conv = db.get(RFxConversation, UUID(current["conversation_id"]))
        from app.models import QuestionnaireQuestion
        from sqlmodel import select
        line = db.exec(select(RFxLine).where(RFxLine.version_id == persisted.id)).one()
        question = db.exec(select(QuestionnaireQuestion).where(QuestionnaireQuestion.version_id == persisted.id)).one()
        api.check("D11 L10 L11 L19", persisted.response_deadline.tzinfo is not None and conv.version_id == persisted.id
                  and persisted.created_at.tzinfo is not None and line.line_code == "QA-01" and question.question_code == "DOC",
                  "UTC-aware ORM timestamps and exact line and questionnaire relationships to the saved RFx version",
                  data={"deadline": persisted.response_deadline})
    checks = [
        ("D01 D02 D03", "2026-12-10T18:00:00+05:30", "2026-12-10T12:30:00+00:00"),
        ("D04", "2026-12-10T12:30:00Z", "2026-12-10T12:30:00+00:00"),
        ("D09", "2026-12-15T17:00:00+05:30", "2026-12-15T11:30:00+00:00"),
    ]
    for ids, source, expected in checks:
        resp, doc, elapsed = patched(c, url, response_deadline=source)
        api.check(ids, resp.status_code == 200 and doc["version"]["response_deadline"] == expected, f"{source} saved as {doc.get('version', {}).get('response_deadline')}", elapsed=elapsed)
    response, doc, elapsed = patched(c, url, response_deadline="2026-02-31")
    api.check("D06 P09", response.status_code == 422 and "date" in str(doc).lower(), "Invalid date returns a field-level format message", data=doc, elapsed=elapsed)
    response, doc, elapsed = patched(c, url, response_deadline="2020-01-01T12:00:00Z")
    api.check("D07", response.status_code == 422 or bool(doc.get("missing_required_fields")) or bool(doc.get("pending_assumptions")),
              f"A past cutoff returned {response.status_code} with no date blocker", data={"deadline": doc.get("version", {}).get("response_deadline")}, defect="QA-P5-02", elapsed=elapsed)
    response, doc, elapsed = patched(c, url, response_deadline="2026-12-10")
    initial = any(x["field_key"] == "response_deadline_time" for x in doc["pending_assumptions"])
    response, doc, elapsed = patched(c, url, title="Updated scope title", response_deadline="2026-12-10T17:00:00")
    removed = not any(x["field_key"] == "response_deadline_time" for x in doc["pending_assumptions"])
    publish = c.post(f"{url}/publish", json={"confirm": True})
    api.check("D05", initial and not removed and publish.status_code != 200,
              f"Default pending initially={initial}; same-instant scope save cleared it={removed}; publication HTTP {publish.status_code}", defect="QA-P5-01", elapsed=elapsed)
    fresh, old = seed(c)
    response, doc, elapsed = patched(c, fresh, base_currency="???")
    pub = c.post(f"{fresh}/publish", json={"confirm": True})
    api.check("N05", response.status_code == 422 or pub.status_code != 200, f"Invalid ISO currency update HTTP {response.status_code}, publication HTTP {pub.status_code}", defect="QA-P5-03", elapsed=elapsed)
    fresh, old = seed(c)
    response, doc, elapsed = patched(c, fresh, commercial_terms="12 months commencing 2026-01-01. Net 45.")
    pub = c.post(f"{fresh}/publish", json={"confirm": True})
    api.check("D12", response.status_code == 422 or pub.status_code != 200, f"Commencement before cutoff PATCH {response.status_code}, publication {pub.status_code}", defect="QA-P5-02", elapsed=elapsed)
    fresh, old = seed(c)
    response, doc, elapsed = patched(c, fresh, line_items=[{**fixture_line, "requested_quantity": "35"}])
    stored = doc["field_provenance"].get("line_items.QA-01.requested_quantity", {})
    api.check("J15", doc["line_items"][0]["requested_quantity"] == "35.0000" and stored.get("value") in {"35","35.0000"},
              f"The saved quantity is {doc['line_items'][0]['requested_quantity']}; displayed provenance value is {stored.get('value')}", elapsed=elapsed, defect="QA-P5-04")
    neg, _, elapsed = patched(c, fresh, line_items=[{**fixture_line, "requested_quantity": "-1"}])
    api.check("J16 N06", neg.status_code == 422 and c.get(fresh).json()["line_items"][0]["requested_quantity"] == "35.0000",
              "Negative quantity rejected with HTTP 422, prior positive quantity persists", elapsed=elapsed)
    malformed = c.patch(f"{fresh}/draft", json={"unexpected": "QA"})
    empty = c.post(f"{fresh}/messages", json={"message": ""})
    nonexistent = c.get(f"/api/rfx/conversations/{uuid4()}")
    too_long = c.post(f"{fresh}/messages", json={"message": "x" * 12001})
    api.check("N01 N02 N03 N07", (malformed.status_code,empty.status_code,nonexistent.status_code,too_long.status_code)==(422,422,404,422),
              "Unknown patch field, missing message, unknown RFx ID and overlength message rejected",
              data=[malformed.status_code,empty.status_code,nonexistent.status_code,too_long.status_code])
    api.check("N15", all("traceback" not in r.text.lower() for r in (malformed, empty, nonexistent, too_long)), "No stack traces in sampled validation responses")
    first, second = draft_url(c), draft_url(c)
    bad = attachment(c, first, b"invalid", "not-a-workbook.xlsx")
    big = attachment(c, first, b"x"*(10*1024*1024+1), "large.csv")
    unknown = c.post(f"{first}/messages", json={"message":"Review", "attachment_ids":[str(uuid4())]})
    stored = attachment(c, first)
    aid = stored.json()["id"]
    cross = c.post(f"{second}/messages", json={"message":"Review", "attachment_ids":[aid]})
    api.check("N04 N08 N09", (unknown.status_code,big.status_code,bad.status_code)==(404,413,422),
              "Invalid attachment ID, 10 MB boundary, and mismatched file content were rejected", data=[unknown.status_code,big.status_code,bad.status_code])
    api.check("G20 G21 G22", cross.status_code == unknown.status_code == 404 and not c.get(second).json()["staged_attachments"], "Only the owned staging record is visible; unknown and foreign RFx attachments are rejected", data={"other_draft":cross.status_code,"unknown":unknown.status_code})
    attach = c.delete(f"{first}/attachments/{aid}")
    again = attachment(c, first)
    api.check("G06 G07", attach.status_code == 204 and again.status_code == 201 and again.json()["id"] != aid, "Staged file removed and re-uploaded with a new ID (API)")
    cfg = settings.cors_origins[0]
    cors = c.options("/api/events", headers={"Origin":cfg,"Access-Control-Request-Method":"GET"})
    denied = c.options("/api/events", headers={"Origin":"https://example.invalid","Access-Control-Request-Method":"GET"})
    api.check("N16", cors.status_code == 200 and denied.status_code != 200, "Configured local frontend origin allowed; a synthetic unconfigured origin rejected", data=[cors.status_code,denied.status_code])
    with app.state.engine.connect() as db:
        foreign = db.execute(text("PRAGMA foreign_key_check")).all()
    api.check("L20", not foreign, "PRAGMA foreign_key_check returned zero rows on the isolated API database")
    fresh, old = seed(c)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(patched, c, fresh, objective=text) for text in ("QA first editor", "QA second editor")]
        editing = [f.result()[0].status_code for f in futures]
    api.check("L17", 409 in editing, f"Two same-field concurrent edits returned {editing}; persisted objective={c.get(fresh).json()['event']['objective']}", defect="QA-P5-06")
    test_imports(c)
    test_faults(c, app)


def test_imports(c):
    # Standard workbook rows used only in synthetic QA databases.
    clean = ["QA-10", "Long carton", 100, "pcs", "5-ply kraft"]
    duplicate = ["QA-10", "Another carton", 200, "pcs", "7-ply kraft"]
    for critical, missing_id, label in ((0, "H18", "item code"), (2, "H16 M04", "quantity"), (3, "H17", "unit")):
        invalid = clean.copy()
        invalid[critical] = None
        url = draft_url(c)
        response, data, elapsed = apply_mapping(c, url, make_book([invalid]))
        report = data.get("requirement_import") or {}
        api.check(missing_id, response.status_code == 200 and not data.get("line_items") and report.get("review_count")==1,
                  f"Missing {label} held the row for review and saved no fabricated or partial fields", elapsed=elapsed, data=report.get("rows"))
    url = draft_url(c)
    r, data, elapsed = apply_mapping(c, url, make_book([clean, duplicate]))
    rep = data.get("requirement_import") or {}
    api.check("H19 I13", rep.get("review_count")==2 and not data["line_items"], "Both rows sharing one code remain visible for review and neither was saved", data=rep.get("rows"), elapsed=elapsed)
    r, data, elapsed = apply_mapping(c, draft_url(c), make_book([clean, ["QA-11", "Similar carton", 33, "boxes", "5-ply"]]))
    api.check("H20 H23", [(x["line_code"],x["requested_uom"]) for x in data["line_items"]] == [("QA-10","pcs"),("QA-11","boxes")], "Similar descriptions and mixed units were preserved as distinct coded items", elapsed=elapsed)
    special = "Pallet with en dash – and technical symbols × ≤ ±"
    long_spec = special + "\n" + "buyer requires traceable technical evidence. " * 115
    r, data, elapsed = apply_mapping(c, draft_url(c), csv_bytes([["Item code", "Description", "Quantity", "UOM", "Technical specifications"],
                   ["0007", "Carton, \"XL\"", "1.125", "pcs", long_spec]]), name="qa-csv.csv")
    actual = data.get("line_items",[])
    api.check("H21 H22 H24 H29 H36", len(actual)==1 and actual[0]["line_code"]=="0007" and actual[0]["description"]=='Carton, "XL"'
              and actual[0]["requested_quantity"]=="1.1250" and actual[0]["specifications"]==long_spec,
              "UTF-8 CSV preserved quoted comma/quote text, code 0007, decimal 1.125 and a long Unicode specification", elapsed=elapsed)
    r, data, elapsed = apply_mapping(c, draft_url(c), make_book([clean,[None]*5,["QA-11","Second",200,"pcs","3-ply"]],
                     title="Synthetic requirement", add_summary=True, extra_sheet=True), shots=mapping_response([layout(2,2)]))
    rep = data.get("requirement_import") or {}
    api.check("H09 H10 H11 H12 H39", rep.get("imported_count")==2 and rep.get("excluded_count")==5,
              "Two procurement lines imported; extra sheet, title, header, blank and grand total reconciled as five exclusions",
              data=rep.get("rows"), elapsed=elapsed)
    r, data, elapsed = apply_mapping(c, draft_url(c), make_book([["QA-10","Carton","=1+2","pcs","5-ply"]]))
    api.check("H25", data["requirement_import"]["review_count"]==1 and not data["line_items"],
              "Formula quantity explicitly requires a verified value", data=data["requirement_import"]["rows"],elapsed=elapsed)
    no_specs = make_book([["S-1","Carton",2,"pcs",None]])
    r, data, elapsed = apply_mapping(c, draft_url(c), no_specs)
    api.check("M05", data["requirement_import"]["review_count"]==1 and not data["line_items"], "Missing technical specification is held for review", elapsed=elapsed)
    url = draft_url(c)
    er, empty, _ = apply_mapping(c, url, make_book([]))
    corrupt = upload(c,url,b"this is not XLSX")
    unsupported = upload(c,url,b"unsupported","file.txt")
    api.check("H32 H33 H35 M13", empty.get("requirement_import",{}).get("imported_count")==0 and corrupt.status_code==422 and unsupported.status_code==415,
              "Header-only workbook saved zero rows, corrupt XLSX returned 422, unsupported extension returned 415", data={"empty": er.status_code,"corrupt":corrupt.status_code,"extension":unsupported.status_code})
    for count, case in [(50,"H30 Q06"),(100,"H31 Q07 Q08")]:
        url = draft_url(c)
        rows = [[f"Q-{n:03}",f"Carton {n}",n,"pcs","5-ply"] for n in range(1,count+1)]
        response,data,elapsed=apply_mapping(c,url,make_book(rows))
        t=perf_counter()
        reopened=c.get(url).json()
        read_elapsed=round(perf_counter()-t,3)
        actual=reopened["line_items"]
        api.check(case, len(actual)==count and all(x["line_code"]==row[0] and x["requested_quantity"]==f"{row[2]}.0000" for x,row in zip(actual,rows)),
                  f"{count} exact codes and quantities after GET; import {elapsed:.3f}s, reopen API {read_elapsed:.3f}s", elapsed=elapsed)
    url, baseline = seed(c)
    content = make_book([clean,["QA-11","Ambiguous row",None,"pcs","3-ply"]])
    r,data,elapsed=apply_mapping(c,url,content)
    api.check("I14 I15 L15", substantive(data)==substantive(baseline) and data["requirement_import"]["review_count"]==1,
              "Mixed valid/invalid workbook was blocked atomically with exact row reason", data=data["requirement_import"]["rows"],elapsed=elapsed)
    repaired=make_book([clean,["QA-11","Corrected row",45,"pcs","3-ply"]])
    failure=mapping_response([],status="incomplete")
    r,failed,elapsed=apply_mapping(c,url,repaired,shots=failure)
    api.check("I06 O12", failed["requirement_import"]["status"]=="failed" and substantive(failed)==substantive(baseline),
              "Simulated incomplete Responses mapping left the draft untouched and returned retryable report", elapsed=elapsed)
    for ids, mock in [("I07",mapping_response(content="{invalid")),("I03 I05",mapping_response([layout(),layout()]))]:
        r,data,elapsed=apply_mapping(c,url,repaired,shots=mock)
        api.check(ids if ids=="I07" else "I05", data["requirement_import"]["status"]=="failed" and substantive(data)==substantive(baseline),
                  "Wrong mapping envelope or duplicate mapped worksheet identifiers safely rejected",elapsed=elapsed)
    r,good,elapsed=apply_mapping(c,url,repaired)
    repeat=upload(c,url,repaired)
    api.check("I01 I02 I11 I12", good["requirement_import"]["imported_count"]==2 and len(good["line_items"])==3
              and repeat.json()["requirement_import"]["status"]=="already_imported" and repeat.json()["line_items"]==good["line_items"],
              "Corrected workbook imported once into the RFx, preserved its original item, and repeated upload added zero",elapsed=elapsed)
    r,conflict,elapsed=apply_mapping(c,url,make_book([["QA-10","Different",500,"pcs","3-ply"]]))
    api.check("I13", conflict["requirement_import"]["review_count"]==1 and conflict["line_items"]==good["line_items"],
              "An existing line code collision is visible and does not overwrite quantity",elapsed=elapsed)


def test_faults(c, app):
    request = Request("POST","https://api.openai.com/v1/responses")
    faults = [
        ("O07", AuthenticationError("synthetic credential failure", response=Response(401,request=request), body=None)),
        ("O08", APITimeoutError(request)),
        ("O09", RateLimitError("synthetic rate limit",response=Response(429,request=request),body=None)),
        ("O10", InternalServerError("synthetic 5xx",response=Response(500,request=request),body=None)),
    ]
    for ids, exception in faults:
        url,before=seed(c)
        t=perf_counter()
        with patch("openai.resources.responses.Responses.create", side_effect=exception):
            resp, body=send(c,url,"QA fault scenario. Use Net 60.")
        elapsed=round(perf_counter()-t,3)
        after=c.get(url).json()
        api.check(ids+" O18", resp.status_code==502 and substantive(before)==substantive(after)
                  and after["retry_message_id"] and "retry" in json_text(body).lower(),
                  f"Injected {type(exception).__name__}, buyer message preserved and draft unchanged", data=body, elapsed=elapsed)
    url,before=seed(c)
    raw=make_book([["FAIL-01","Fault-injected carton",32,"pcs","5-ply"]])

    def fail_insert(conn,cursor,statement,parameters,context,executemany):
        if statement.lstrip().upper().startswith("INSERT INTO RFX_REQUIREMENT_IMPORT"):
            raise __import__("sqlite3").IntegrityError("QA simulated constraint")

    event.listen(app.state.engine,"before_cursor_execute",fail_insert)
    try:
        resp,result,elapsed=apply_mapping(c,url,raw)
    finally:
        event.remove(app.state.engine,"before_cursor_execute",fail_insert)
    api.check("I08 L14", resp.status_code in (409,500) and substantive(c.get(url).json())==substantive(before),
              f"Injected an import persistence failure and confirmed rollback; HTTP {resp.status_code}",elapsed=elapsed)


def json_text(value):
    import json
    return json.dumps(value)


if __name__=="__main__":
    api = Recorder("api-cases.jsonl", "Isolated FastAPI and SQLite integration")
    ids_and_codes()
