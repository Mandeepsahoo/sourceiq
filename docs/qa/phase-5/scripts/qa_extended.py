"""Additional isolated test cases for format edges, update atomicity and simulated AI behavior."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from qa_common import BUYER, Recorder, attachment, draft_url, make_book, send, substantive, upload
from qa_api import base_patch, layout, mapping_response, patched
from app.config import Settings
from app.main import create_app
from app.models import RFxVersion
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from io import BytesIO
from sqlmodel import Session, select

rec = Recorder("extended-cases.jsonl", "Isolated API and workbook fixtures; provider simulation where stated")


def modeled(client, url, text, args, reply="QA result", *, cyclic=False):
    responses = []
    if args is not None:
        responses.append(SimpleNamespace(output=[SimpleNamespace(type="function_call",name="update_rfx_draft",call_id="qa",arguments=json.dumps(args))],output_text=""))
    responses.append(SimpleNamespace(output=[],output_text=json.dumps({"message":reply,"assumptions":[],"clarifying_questions":[]})))
    used = []
    def next_response(**kwargs):
        used.append(kwargs)
        return responses[0] if cyclic else responses.pop(0)
    model=SimpleNamespace(responses=SimpleNamespace(create=next_response))
    with patch("app.rfx_copilot._client",return_value=model):
        response,data=send(client,url,text)
    return response,data,used


def fixture_with_metadata(kind):
    content=make_book([[" QA-01".strip(),"Description",1,"pcs","Buyer technical value"],["QA-02","Second",2,"pcs","Other technical value"]])
    book=load_workbook(BytesIO(content))
    sheet=book.active
    expected=2
    if kind=="hidden":
        sheet.row_dimensions[3].hidden=True
        alternate=book.create_sheet("Second data worksheet")
        alternate.sheet_state="hidden"
        alternate.append(["Item code","Description","Quantity","UOM","Technical specifications"])
        alternate.append(["QA-03","Hidden worksheet item",3,"pcs","Buyer approved spec"])
        expected=3
    elif kind=="filtered":
        sheet.auto_filter.ref="A1:E3"
        sheet.auto_filter.add_filter_column(0,["QA-01"])
        sheet.row_dimensions[3].hidden=True
    else:
        sheet.insert_rows(1)
        sheet.merge_cells("A1:E1")
        sheet["A1"]="Buyer metadata above detailed headers"
    data=BytesIO()
    book.save(data)
    book.close()
    return data.getvalue(),expected


def run(c):
    for kind,ids in (("hidden","H27"),("filtered","H28"),("merged","H26")):
        fixture,expected=fixture_with_metadata(kind)
        decisions=[layout(row=2 if kind=="merged" else 1)]
        if kind=="hidden":
            decisions.append(layout(2))
        provider=SimpleNamespace(responses=SimpleNamespace(create=lambda **_: mapping_response(decisions)))
        t=perf_counter()
        with patch("app.rfx_copilot._client",return_value=provider):
            result=upload(c,draft_url(c),fixture).json()
        report=result["requirement_import"]
        rec.check(ids,report["imported_count"]==expected,f"{kind} layout imported {report['imported_count']}/{expected} physical items; worksheet row references retained",
                  data={"rows":report["rows"]},elapsed=round(perf_counter()-t,3))

    url=draft_url(c)
    # Empty user message alone is rejected. Filename handling is tested with an
    # ordinary relative name, not a traversal or execution payload.
    staged=attachment(c,url,filename="qa-subfolder/QA buyer workbook.xlsx")
    provided=staged.json()
    rec.check("N10",staged.status_code==201 and provided["filename"]=="QA buyer workbook.xlsx",
              "Relative filename label was reduced to its basename; bytes are stored in SQLite rather than a filename-selected path",
              data={"filename":provided.get("filename")})
    # Failure after successful upload must not bind or delete the staged source if the request is rejected.
    r=c.post(f"{url}/messages",json={"message":"Import QA items", "attachment_ids":[provided["id"]], "request_id":"not-a-uuid"})
    retained=c.get(url).json()
    rec.check("G24",r.status_code==422 and retained["staged_attachments"][0]["id"]==provided["id"] and not retained["messages"],
              "Validation failure left the uploaded attachment staged and no user turn was accepted; browser prompt preservation is separate",
              data={"http":r.status_code,"staged_attachment":retained["staged_attachments"][0]["filename"]},method="API; frontend rejection behavior separately evidenced by browser outage")
    c.delete(f"{url}/attachments/{provided['id']}")

    faulty_url=draft_url(c)
    _,prior,_=patched(c,faulty_url,**base_patch)
    invalid_patch={"commercial_terms":"QA attempted accidental term change", "response_deadline":"2026-02-31"}
    res,_,elapsed=patched(c,faulty_url,**invalid_patch)
    rec.check("E15 L13",res.status_code==422 and substantive(c.get(faulty_url).json())==substantive(prior),
              "A valid term plus invalid calendar date in one direct PATCH was rolled back as a group",elapsed=elapsed)
    pending_input={"title":"QA corrected value", "unrecognized_qa_metadata":"Unsupported field"}
    # Simulate the provider suggesting an unexpected key. All later simulated calls
    # return valid empty narrative content so a model correction cannot introduce data.
    res,data,requests=modeled(c,faulty_url,"QA structured schema check",pending_input)
    current=c.get(faulty_url).json()
    leaked="unrecognized_qa_metadata" in current["event"] or "unrecognized_qa_metadata" in current["version"]
    rec.check("M18",not leaked and res.status_code==200 and bool(data["turn_feedback"]["rejected_changes"]),
              "Unexpected AI field was rejected while other validated fields remained visible",data=data.get("turn_feedback"))

    mock_url=draft_url(c)
    res,data,requests=modeled(c,mock_url,"QA bounded provider tool loop",{"title":"QA bounded"},cyclic=True)
    rec.check("O17 Q12",len(requests)<=5 and bool(data.get("retry_message_id")),
              f"Repeated model tool request stopped after {len(requests)} calls and exposed saved-message retry",data=data.get("turn_feedback"))
    # A simulated tool does not modify the RFx when it returns text only.
    request,review,reqs=modeled(c,mock_url,"Review QA only",None,"No changes requested.")
    rec.check([],request.status_code==200 and review["event"]["title"]=="QA bounded",
              "Isolated text-only reply on unrelated turn preserved the existing draft; live irrelevant-input behavior not covered",
              method="API with simulated provider; verifies persistence path only")

    version_url=draft_url(c)
    _,before,_=patched(c,version_url,**base_patch)
    response=c.post(f"{version_url}/publish",json={"confirm":True})
    response.raise_for_status()
    version=response.json()["version"]
    with Session(c.app.state.engine) as session:
        version_ids=[UUID(version["id"]),UUID(before["version"]["id"])]
        snapshots=session.exec(select(RFxVersion).where(RFxVersion.id.in_(version_ids))).all()
        links=[{"number":row.version_number,"status":row.status,"supersedes":row.supersedes_version_id} for row in snapshots]
    published=next((row for row in links if row["status"]=="published"),None)
    assert published and len(links)==2
    rec.check([],str(published["supersedes"])==before["version"]["id"],
              "Published version 2 and superseded version 1 both exist, but version 2 has no explicit predecessor linkage",
              data={"http":response.status_code,"versions":links},defect="QA-P5-12")


if __name__=="__main__":
    with TemporaryDirectory(prefix="sourceiq-phase5-extended-") as tmp:
        from app.config import Settings
        from app.main import create_app
        with TestClient(create_app(Settings(database_url=f"sqlite:///{Path(tmp,'audit.db').as_posix()}")),raise_server_exceptions=False) as c:
            run(c)
