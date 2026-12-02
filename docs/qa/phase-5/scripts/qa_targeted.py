"""Additional bounded live turns on disposable draft data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from qa_common import EVIDENCE, Recorder, draft_url, send, substantive
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from openai.resources.responses import Responses

rec = Recorder("targeted-cases.jsonl", "Real OpenAI Responses API through isolated FastAPI and SQLite")
log = EVIDENCE / "targeted-provider.jsonl"
log.write_text("", encoding="utf-8")
real = Responses.create
calls = 0
label = ""


def traced(self, *args, **kwargs):
    global calls
    if calls >= 18:
        raise RuntimeError("Supplemental QA provider limit reached")
    calls += 1
    t = perf_counter()
    result = real(self, *args, **kwargs)
    with log.open("a", encoding="utf-8") as out:
        print(json.dumps({"scenario": label, "id":result.id,"model":result.model,
              "status":result.status,"input_tokens":result.usage.input_tokens,
              "cached_tokens":getattr(result.usage.input_tokens_details,"cached_tokens",0),
              "output_tokens":result.usage.output_tokens,"seconds":round(perf_counter()-t,3),
              "schema":kwargs.get("text",{}).get("format",{}).get("name")}),file=out)
    return result


def ask(ids, prompt, assessment, defect=""):
    global label
    label = ids
    before = substantive(client.get(url).json())
    start = perf_counter()
    response, data = send(client, url, prompt)
    elapsed = round(perf_counter()-start, 3)
    after = substantive(client.get(url).json())
    answer = data.get("latest_reply", {}).get("message", "")
    delta = {key:{"before":before[key],"after":after[key]} for key in before if before[key] != after[key]}
    expected, statement = assessment(before, after, answer)
    rec.check(ids,response.status_code == 200 and expected,statement,
              data={"http":response.status_code,"prompt":prompt,"reply":answer,"changed":delta},
              elapsed=elapsed,defect=defect)


def find(draft, code="QA-01"):
    return next((line for line in draft["line_items"] if line["line_code"]==code),{})


if __name__ == "__main__":
    with TemporaryDirectory(prefix="sourceiq-targeted-live-",ignore_cleanup_errors=True) as directory:
        settings=Settings(database_url=f"sqlite:///{(Path(directory)/'test.db').as_posix()}")
        with TestClient(create_app(settings)) as client, patch.object(Responses,"create",traced):
            url=draft_url(client)
            ask("B05 B11 B13 B14 C01 C17 C18 C19",
                "Update the draft using these details in this order:\n- MOQ is 50 cases per order.\n- Set the title to Pallet Fastener QA.\n- RFQ for pallet fasteenrs used by the packing team.\n- Quotes must remain valid for 75 days. Quote GST separately. UOM is cases.\n- Do not create any line items yet.",
                lambda b,a,r:(a["event"]["title"]=="Pallet Fastener QA" and "fastener" in a["event"]["objective"].lower() and all(t in a["version"]["commercial_terms"].lower() for t in ("75","50","gst")) and not a["line_items"],"Checked explicit title, typo, scattered bullets, GST, MOQ and quotation validity in saved scope and terms"),"QA-P5-10B")
            resp=client.patch(f"{url}/draft",json={"line_items":[{"line_code":"QA-01","description":"Pallet Fastener","requested_quantity":"2000","requested_uom":"cases","specifications":"304 steel"},{"line_code":"QA-02","description":"Inspection kit","requested_quantity":"20","requested_uom":"kits","specifications":"sealed"}]})
            resp.raise_for_status()
            ask("J01", "Increase the quantity of QA-01 by 5,000 cases. Do not modify other fields or items.",
                lambda b,a,r:(float(find(a).get("requested_quantity") or 0)==7000 and find(a,"QA-02")==find(b,"QA-02"),"Expected additive change from 2,000 to 7,000 cases; neighbor line compared"),"QA-P5-10A")
            ask("J02 J04 J05", "Replace the quantity of QA-01 with exactly 5,000 cases (do not add 5,000). Change its description to Stainless pallet fasteners and technical specification to 316 stainless steel. Leave QA-02 intact.",
                lambda b,a,r:(float(find(a).get("requested_quantity") or 0)==5000 and find(a).get("description")=="Stainless pallet fasteners" and find(a).get("specifications")=="316 stainless steel" and find(a,"QA-02")==find(b,"QA-02"),"Checked exact replacement, description, specification and untouched neighbor"),"QA-P5-10A")
            ask("J03 J11","Decrease QA-01 by 500 cases. Set the quantity of QA-02 to 25 kits. Do not change anything else.",
                lambda b,a,r:(float(find(a).get("requested_quantity") or 0)==float(find(b).get("requested_quantity") or 0)-500 and float(find(a,"QA-02").get("requested_quantity") or 0)==25 and all(b[k]==a[k] for k in ("event","version","questionnaire")),"Compared specified decrement and replacement with prior quantities and unrelated groups"),"QA-P5-10A")
            ask("J09", "Change the quantity of existing item QA-99 to 55. Do not add a new item.",
                lambda b,a,r:(b==a and any(word in r.lower() for word in ("no line","not found","does not exist","couldn't find","could not find","don't see","not in","could not apply")),"Checked that unknown item code did not fabricate a line and answer identified problem"),"QA-P5-10A")
            ask("J08", "Delete only QA-02 from this draft; keep all other information.",
                lambda b,a,r:(not find(a,"QA-02") and find(a)==find(b),"Checked targeted deletion; retained other line"),"QA-P5-05")
            ask("E08 M06", "For the existing QA-01, set the quantity to both 4,200 and 7,100 cases. I don't know which quantity is correct and cannot choose yet.",
                lambda b,a,r:(b==a and ("4,200" in r or "4200" in r) and ("7,100" in r or "7100" in r),"Checked quantity contradiction without authorizing draft mutation"),"QA-P5-10A")
