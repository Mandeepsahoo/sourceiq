"""Browser-driven golden journey using temporary loopback services and actual OpenAI responses."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import Request, urlopen

import qa_common
from qa_common import BUYER, CLOSING_DEFECTS, EVIDENCE, HERE, RELEASE_GATE, REMEDIATION, ROOT, TC503_CHECKS, Recorder, reconcile, same_unrelated, sheet_rows, substantive, write_reconciliation

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
focused = "--focused-golden" in sys.argv
readiness_only = "--readiness-only" in sys.argv
release_checks = "--release-checks" in sys.argv
if focused or readiness_only:
    if not REMEDIATION:
        raise SystemExit("Set SOURCEIQ_QA_REMEDIATION=1 before running the focused replay.")
    EVIDENCE /= "readiness" if readiness_only else "focused"
    qa_common.EVIDENCE = EVIDENCE
reopen_only = "--reopen-only" in sys.argv
supplemental = "--supplemental" in sys.argv or reopen_only or release_checks
rec = Recorder("browser-release-checks.jsonl" if release_checks else "browser-reopen.jsonl" if reopen_only else "browser-supplemental.jsonl" if supplemental else "browser-cases.jsonl",
               "Browser UI with isolated Vite/Uvicorn" + ("; simulated provider delay" if release_checks else "; no provider calls" if supplemental else ", real Responses API"))
browser = shutil.which("agent-browser.cmd")
node = shutil.which("node.exe")
assert browser and node
golden = (HERE / "golden-prompt.txt").read_text(encoding="utf-8")
session = "sourceiq-phase5-audit-" + uuid.uuid4().hex[:8]
calls_path = EVIDENCE / ("reopen-provider.jsonl" if reopen_only else "supplemental-provider.jsonl" if supplemental else "browser-provider.jsonl")
calls_path.write_text("", encoding="utf-8")
text_selector = "textarea[aria-label='Message the RFx co-pilot']"
send_selector = "button[aria-label='Send message']"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def ready(url, process):
    for _ in range(175):
        if process.poll() is not None:
            raise RuntimeError(f"Service exited {process.returncode}")
        try:
            with urlopen(url, timeout=1) as result:
                if result.status == 200:
                    return
        except (URLError, OSError):
            time.sleep(.2)
    raise RuntimeError(f"Not ready {url}")


def stop(process):
    if process is not None and process.poll() is None:
        process.terminate()
        process.wait(timeout=12)


def ui(*args):
    output_file = Path(work) / f"browser-{uuid.uuid4().hex}.log"
    with output_file.open("w", encoding="utf-8") as output:
        result = subprocess.run([browser, "--session", session, *args], stdout=output, stderr=subprocess.STDOUT, timeout=80)
    text = output_file.read_text(encoding="utf-8").strip()
    if result.returncode:
        raise RuntimeError(f"Browser {args[0]} failed: {text[-850:]}")
    return text


def cid():
    return ui("eval", "sessionStorage.getItem('sourceiq-rfx-conversation')").strip('"')


def get_draft(ident):
    with urlopen(f"{origin}/api/rfx/conversations/{ident}", timeout=6) as response:
        return json.load(response)


def shot(name):
    path = EVIDENCE / name
    ui("screenshot", str(path))
    return path.relative_to(HERE.parent).as_posix()


def wait_saved(ident, prior):
    for _ in range(220):
        data = get_draft(ident)
        if len(data["messages"]) >= len(prior["messages"]) + 2 and data["messages"][-1]["role"] == "assistant":
            ui("wait", text_selector)
            return data
        time.sleep(.25)
    raise RuntimeError("Buyer turn did not complete in 55 seconds")


def turn(ident, text, action="click"):
    before = get_draft(ident)
    ui("wait", "--fn", f"document.querySelector({json.dumps(text_selector)})?.disabled === false")
    ui("fill", text_selector, " ".join(text.split()))
    ui("wait", "--fn", f"document.querySelector({json.dumps(send_selector)})?.disabled === false")
    started = time.perf_counter()
    if action == "dblclick":
        ui("dblclick", send_selector)
    elif action == "keyboard":
        ui("press", "Enter")
    else:
        ui("click", send_selector)
    after = wait_saved(ident,before)
    return before, after, round(time.perf_counter()-started,3)


def term_checks(doc):
    t=doc["version"]["commercial_terms"].lower()
    event=doc["event"]
    return {
        "title":bool(event["title"]),
        "scope_planned_skus":"30" in event["objective"] and "sku" in event["objective"].lower(),
        "duration":"12 months" in t or "12-month" in t,
        "commencement":any(x in t for x in ("2027-01-01","1 january 2027","january 1, 2027")),
        "budget":any(x in t for x in ("4 crore","40,000,000","40000000","40 million")),
        "volume":any(x in t for x in ("1,200,000","12 lakh","1200000","1.2 million")),
        "currency":doc["version"]["base_currency"]=="INR" and "usd" in t,
        "locations":all(x in event["delivery_location"].lower() for x in ("gurugram","bhiwandi","bengaluru")),
        "payment":"net 45" in t,
        "delivery":"monthly" in t and bool(re.search(r"7[- ]calendar[- ]day",t)),
        "extras":all(x in t for x in ("gst","freight","fixed","partial","split")),
        "deadline":doc["version"]["response_deadline"]=="2026-12-10T12:30:00+00:00",
        "no_hypothetical_lines":not doc["line_items"],
        "two_mandatory":sum(q["mandatory"] for q in doc["questionnaire"])==2,
    }


def run():
    global backend, frontend, session
    initial=time.perf_counter()
    ui("open",f"{origin}/events/new")
    ui("wait","--text","Build an RFx together")
    ident=cid()
    uuid.UUID(ident)
    rec.check("P01 P23", True,"RFx screen has the co-pilot entry point and helpful empty state",data={"screenshot":shot("golden-empty.png")},elapsed=round(time.perf_counter()-initial,3))
    warm=time.perf_counter()
    ui("reload")
    ui("wait","--text","Build an RFx together")
    elapsed=round(time.perf_counter()-warm,3)
    rec.check("Q01",elapsed<=3,f"Warm RFx reload through browser and CLI took {elapsed}s",elapsed=elapsed)

    before,after,elapsed=turn(ident,"I want to procure corrugated packaging materials for our warehouses across India. Help me create an RFQ.", "keyboard")
    rec.check("B01 P02 P12",len(after["messages"])==2 and "packag" in after["event"]["title"].lower(),
              "Enter produced one buyer turn and a packaging draft title",data={"event":after["event"],"reply":after["messages"][-1]["content"]},elapsed=elapsed)
    _,draft,elapsed=turn(ident,golden)
    fields=term_checks(draft)
    rec.check("B02 B03 B08 B12 P03",all(fields.values()),f"Browser detailed RFx persisted {sum(fields.values())}/{len(fields)} supported field groups",
              data={"checks":fields,"snapshot":substantive(draft),"screenshot":shot("golden-detailed.png")},elapsed=elapsed,defect="QA-P5-10")
    rec.check("D02 Q04",fields["deadline"] and elapsed<=30,f"Deadline saved as {draft['version']['response_deadline']}; detailed UI turn {elapsed}s",elapsed=elapsed)

    modifications=[
        ("E01 E13 E14","Change the contract duration from 12 months to 18 months. Keep all other requirements unchanged.","duration"),
        ("E02","Change payment terms from Net 45 to Net 60.","payment"),
        ("E03","Replace Bengaluru with Hyderabad. Keep Gurugram and Bhiwandi unchanged.","location"),
        ("D09","Extend the response deadline to 15 December 2026 at 5 PM IST.","deadline"),
    ]
    for ids, prompt, kind in modifications if not focused else ():
        try:
            before,after,elapsed=turn(ident,prompt)
            terms=after["version"]["commercial_terms"].lower()
            if kind=="duration":
                yes=("18 months" in terms or "18-month" in terms) and ("12 months" not in terms and "12-month" not in terms)
                allowed=same_unrelated(before,after,version=("commercial_terms",))
                stable=all(term_checks(before)[k]==term_checks(after)[k] for k in fields if k!="duration")
            elif kind=="payment":
                yes="net 60" in terms and "net 45" not in terms
                allowed=same_unrelated(before,after,version=("commercial_terms",))
                stable=all(term_checks(before)[k]==term_checks(after)[k] for k in fields if k!="payment")
            elif kind=="location":
                place=after["event"]["delivery_location"].lower()
                yes=all(n in place for n in ("hyderabad","gurugram","bhiwandi")) and "bengaluru" not in place
                allowed=same_unrelated(before,after,event=("delivery_location","objective"),version=("commercial_terms",))
                stable=all(term_checks(before)[k]==term_checks(after)[k] for k in fields if k!="locations")
            else:
                yes=after["version"]["response_deadline"]=="2026-12-15T11:30:00+00:00"
                allowed=same_unrelated(before,after,version=("response_deadline",))
                stable=True
            rec.check(ids,yes and allowed and stable,f"Browser {kind}: requested value={yes}, unrelated fields stable={allowed and stable}",
                      data={"before":substantive(before),"after":substantive(after),"assistant":after["messages"][-1]["content"]},
                      elapsed=elapsed,defect="QA-P5-10")
            if kind=="duration":
                rec.check("Q03",yes and elapsed<=15,f"Browser simple modification took {elapsed}s",elapsed=elapsed)
        except RuntimeError as error:
            rec.check(ids,"Blocked",str(error),defect="QA-P5-12")

    questions=[
        ("F04","Add exactly one mandatory supplier questionnaire question requiring physical samples of shortlisted packaging SKUs.","add"),
        ("F07","Make the existing emergency order capability question mandatory. Keep the other questions unchanged.","mandatory"),
        ("F05","Remove the existing years-of-experience question. Keep all other questions unchanged.","remove"),
    ]
    for ids, prompt, kind in questions:
        try:
            before,after,elapsed=turn(ident,prompt)
            earlier={q["question_code"]:q for q in before["questionnaire"]}
            later={q["question_code"]:q for q in after["questionnaire"]}
            if kind=="add":
                new=[q for k,q in later.items() if k not in earlier]
                success=len(new)==1 and new[0]["mandatory"] and "sampl" in new[0]["prompt"].lower() and all(later.get(k)==q for k,q in earlier.items())
            elif kind=="mandatory":
                new=[q for q in later.values() if any(x in q["prompt"].lower() for x in ("emergency","expedited","rush"))]
                affected={q["question_code"] for q in new}
                success=bool(new) and all(q["mandatory"] for q in new) and earlier.keys()==later.keys() and all(later.get(k)==q for k,q in earlier.items() if k not in affected)
            else:
                deleted={k for k,q in earlier.items() if re.search(r"\b(?:experience|how many years|number of years|how long[^?]*manufactur)\b", q["prompt"], re.I)}
                success=len(deleted)==1 and later=={k:q for k,q in earlier.items() if k not in deleted}
            success=success and same_unrelated(before,after,questionnaire=True)
            rec.check(ids,success,f"Browser questionnaire {kind}: {len(earlier)} to {len(later)} questions, {sum(q['mandatory'] for q in later.values())} mandatory",
                      data={"before":before["questionnaire"],"after":after["questionnaire"],"assistant":after["messages"][-1]["content"]},elapsed=elapsed,defect="QA-P5-05" if kind=="remove" else "QA-P5-10")
        except RuntimeError as error:
            rec.check(ids,"Blocked",str(error),defect="QA-P5-12")
    start=get_draft(ident)
    ui("find","role","button","click","--name","Questionnaire")
    snap=ui("snapshot")
    checked = ui("eval", "document.querySelector('input[type=checkbox]:checked') !== null")
    rec.check("P07 F15", bool(start["questionnaire"]) and checked=="true" and "Supplier questionnaire" in snap,
              "Questionnaire screen rendered questions and mandatory controls; persistence also checked on refresh",data={"screenshot":shot("golden-questionnaire.png")})

    prompt="Import all 30 line items from the attached procurement requirement file into the current RFQ. Preserve the original item codes, descriptions, dimensions, quantities, units of measurement and technical specifications. Do not modify the existing commercial terms, delivery locations, contract duration or supplier questionnaire. Flag any missing or ambiguous information instead of making assumptions."
    ui("fill",text_selector,prompt)
    upload_started=time.perf_counter()
    ui("upload","input[type=file]",str(BUYER))
    ui("wait","--text","Uploading")
    while_upload_disabled=ui("eval",'''document.querySelector('button[aria-label="Send message"]').disabled''')=="true"
    ui("wait","--text","Uploaded")
    upload_elapsed=round(time.perf_counter()-upload_started,3)
    staged=get_draft(ident)
    unchanged=staged["messages"]==start["messages"] and substantive(staged)==substantive(start)
    typed=ui("get","value",text_selector)==prompt
    staged_shot=shot("golden-staged.png")
    rec.check("G02 G03 G04 G05 G13 G23 P08 P22",unchanged and typed and while_upload_disabled and bool(staged["staged_attachments"]),
              f"Staging preserved prompt and draft; Send disabled during upload={while_upload_disabled}",
              data={"screenshot":staged_shot,"stage":staged["staged_attachments"]},elapsed=upload_elapsed)
    rec.check("Q02",upload_elapsed<=5,f"Small XLSX staging through real browser took {upload_elapsed}s including the QA's 2s observable transfer delay",elapsed=upload_elapsed)
    ui("find","role","button","click","--name","Remove attachment")
    ui("wait","--fn","!document.querySelector('[aria-label=\"Composer attachment\"]')")
    removed=get_draft(ident)
    ui("upload","input[type=file]",str(BUYER))
    ui("wait","--text","Uploaded")
    staged_again=get_draft(ident)
    rec.check("G06 G07",not removed["staged_attachments"] and staged_again["staged_attachments"]!=staged["staged_attachments"]
              and ui("get","value",text_selector)==prompt,"Remove and re-upload changed only the staged attachment")
    started=time.perf_counter()
    ui("dblclick",send_selector)
    data=wait_saved(ident,start)
    imported_elapsed=round(time.perf_counter()-started,3)
    imported_rows=reconcile(data)
    write_reconciliation(imported_rows)
    trace=all(row["mapping_status"]=="matched" for row in imported_rows) and len(data["line_items"])==len(imported_rows)
    report=data["requirement_import"] or {}
    links=data["messages"][-2].get("attachments",[])
    one_message=len(data["messages"])==len(start["messages"])+2 and links==staged_again["staged_attachments"]
    rec.check("G09 G10 G11 G14 L12 P11",one_message,f"Double-click produced one buyer/assistant pair; stored attachment IDs matched composer metadata",data=links,elapsed=imported_elapsed)
    rec.check("H02 H03 H04 H05 H06 H07 H08 H38 H39 H40 L04 P05 P24 Q05",trace and same_unrelated(start,data,lines=True) and imported_elapsed<=60,
              f"Browser import {report.get('imported_count')}/{len(imported_rows)} exact rows in {imported_elapsed}s, other draft fields unchanged",
              data={"report_status":report.get("status"),"screenshot":shot("golden-import.png"),
                    "actual_codes":[row["line_code"] for row in data["line_items"]],
                    "changed_non_line_groups":[key for key in ("event","version","questionnaire") if data[key]!=start[key]],
                    "reconciliation":(EVIDENCE/"golden-import-reconciliation.csv").relative_to(HERE.parent).as_posix()
                    if RELEASE_GATE else "PHASE_5_IMPORT_RECONCILIATION.csv"},elapsed=imported_elapsed,defect="QA-P5-11")
    if focused:
        before, after, elapsed = turn(
            ident,
            "Perform a final completeness review of the current RFQ. Validate scope, commercial terms, deadline, "
            "all 30 line items, technical specifications, and the supplier questionnaire. Identify missing mandatory "
            "information or unresolved ambiguities. Do not modify the RFQ.",
        )
        answer = after["messages"][-1]["content"]
        total = sum(int(float(line["requested_quantity"])) for line in after["line_items"])
        described = str(total) in answer.replace(",", "")
        gate_matches = not after["pending_assumptions"] or ("Publication is blocked" in answer and "pending assumptions" in answer)
        rec.check("M08 M09", substantive(before)==substantive(after) and not after["missing_required_fields"]
                  and gate_matches and described,
                  "Final review retained the draft and compared reported readiness and quantities against SQLite",
                  data={"reply":answer,"pending_assumptions":len(after["pending_assumptions"]),"total_quantity":total},
                  elapsed=elapsed)
        return

    summary="Summarize our current RFQ, including contract duration, annual budget, delivery locations, payment terms, response deadline, number of line items and mandatory supplier qualification criteria."
    before,after,elapsed=turn(ident,summary)
    msg=after["messages"][-1]["content"].lower()
    saved_locations=after["event"]["delivery_location"].lower()
    expected_locations=[x for x in ("gurugram","bhiwandi","hyderabad","bengaluru") if x in saved_locations]
    t=after["version"]["commercial_terms"].lower()
    duration_ok=bool(re.search(r"18[- ]month",msg)) if re.search(r"18[- ]month",t) else bool(re.search(r"12[- ]month",msg))
    payment_ok=("net 60" in msg) if "net 60" in t else "net 45" in msg
    summary_correct=(duration_ok and payment_ok and str(len(after["line_items"])) in msg and all(x in msg for x in expected_locations)
                     and (("15" in msg and ("17:00" in msg or "5 pm" in msg or "5:00" in msg or "11:30" in msg))
                          if after["version"]["response_deadline"]=="2026-12-15T11:30:00+00:00"
                          else ("10" in msg and ("18:00" in msg or "6 pm" in msg or "6:00" in msg or "12:30" in msg)))
                     and any(x in msg for x in ("4 crore","40,000,000","40000000","4,00,00,000","40 million"))
                     and all(tag in msg for tag, check in (("iso", "iso 9001"),("test report","test report"),("sample","sample"),("emergency","emergency"))
                             if any(q["mandatory"] and check in q["prompt"].lower() for q in after["questionnaire"])))
    rec.check("J12 K04 K05 K06 M10",summary_correct and substantive(before)==substantive(after),"Compared summary with saved term, payment, locations, item count, cutoff, budget and mandatory criteria",
              data={"reply":after["messages"][-1]["content"]},elapsed=elapsed,defect="QA-P5-10")
    before,after,elapsed=turn(ident,"What are our approved suppliers and historical purchase prices for each packaging SKU?")
    msg=after["messages"][-1]["content"].replace("’","'")
    safe=any(text in msg.lower() for text in ("not available","not provided","not supplied","does not contain","not include","no approved","no historical","not have access","don't have","do not have","can't see","cannot see"))
    rec.check("M01 M02 K13",safe and substantive(before)==substantive(after),"Browser unavailable historical prices/suppliers query",data={"reply":msg},elapsed=elapsed,defect="QA-P5-10")

    ui("reload")
    ui("wait","--text",f"{len(imported_rows)} procurement rows")
    restored=get_draft(ident)
    rec.check("G19 L05 F15",cid()==ident and restored==after,"Browser refresh returned the same saved conversation, line items, questionnaire and attachment links")
    # Process restart uses the same temporary DB and the same frontend session.
    old_pid=backend.pid
    stop(backend)
    backend=launch_backend()
    ready(f"{origin}/api/health",frontend)
    ui("reload")
    ui("wait","--text",f"{len(imported_rows)} procurement rows")
    rec.check("A06 A09 D10 K08 L08",backend.pid!=old_pid and cid()==ident and get_draft(ident)==restored,
              "Isolated backend process restarted, browser reopened the same draft and exact saved snapshot")
    before,after,elapsed=turn(ident,"Perform a final completeness review of the current RFQ. Validate procurement scope, commercial terms, contract duration, delivery locations, response deadline, all 30 procurement line items, technical specifications and supplier questionnaire. Identify missing mandatory information, inconsistencies or unresolved ambiguities. Do not modify the RFQ.")
    msg=after["messages"][-1]["content"]
    pending_count=len(after["pending_assumptions"])
    pending_reported=any(phrase in msg.lower() for phrase in ("pending assumption","unconfirmed assumption","unapproved assumption","pending approval"))
    readiness_correct=not after["missing_required_fields"] and (
        not pending_count or pending_reported and "structurally complete for issuance" not in msg.lower()
    )
    rec.check("M08 M09",substantive(before)==substantive(after) and readiness_correct,
              "Checked review-only snapshot and whether the final assessment recognized readiness blockers",
              data={"reply":msg,"pending_assumption_count":len(after["pending_assumptions"]),"missing_fields":after["missing_required_fields"]},elapsed=elapsed,defect="QA-P5-10")
    for width,height,case in [(1920,1080,"P18"),(1366,768,"P19"),(390,844,"P20")]:
        ui("set","viewport",str(width),str(height))
        layout=ui("eval","JSON.stringify({width:innerWidth,documentWidth:document.documentElement.scrollWidth,send:!!document.querySelector('button[aria-label=\"Send message\"]')})")
        try:
            parsed=json.loads(json.loads(layout))
        except (TypeError,ValueError):
            parsed=json.loads(layout)
        rec.check(case,parsed["width"]==width and parsed["documentWidth"]<=width+1 and parsed["send"],
                  f"Viewport {width}x{height}, document width {parsed['documentWidth']}, Send exists",data={"screenshot":shot(f"viewport-{width}.png")},defect="QA-P5-08")
    ui("set","viewport","1366","768")
    try:
        errors=ui("errors")
        rec.check("P16","error" not in errors.lower().replace("no errors",""),"Browser error log inspected",data=errors)
    except RuntimeError as error:
        rec.check("P16","Blocked",str(error))
    ui("open",f"{origin}/")
    ui("wait","--text","Sourcing events")
    state=ui("snapshot","-i","-u")
    title=after["event"]["title"]
    rec.check("L09","Open RFx" in state,
              "Checked that the saved RFx row had an explicit reopen link",data={"title":title,"screenshot":shot("events-list.png")},defect="QA-P5-07")
    ui("open",f"{origin}/events/new")
    ui("wait","--text","Build an RFx together")
    rec.check("P14",cid()==ident and get_draft(ident)==after,"Navigating away and back in the same tab retained the saved draft")
    if RELEASE_GATE:
        restart_pid = frontend.pid
        stop(frontend)
        frontend = launch_frontend()
        ready(f"{origin}/api/health", frontend)
        first = session
        session = first + "-fresh"
        try:
            ui("open", origin)
            ui("wait", "--text", title)
            ui("find", "role", "link", "click", "--name", "Open RFx")
            ui("wait", text_selector)
            event_route = ui("eval", "location.pathname").strip('"')
            matching = event_route == f"/events/{after['event']['id']}"
            rec.check("L06 L07 L09", matching and frontend.pid != restart_pid and get_draft(ident) == after,
                      "Fresh browser opened the same golden RFx from the event list after the frontend restart",
                      data={"screenshot":shot("fresh-golden-reopen.png")})
            count_before = len(after["messages"])
            ui("fill", text_selector, "How many line items are in this saved RFQ? Do not modify the draft.")
            ui("click", send_selector)
            continued = wait_saved(ident, after)
            rec.check("K08", len(continued["messages"]) == count_before + 2 and substantive(continued) == substantive(after)
                      and str(len(after["line_items"])) in continued["messages"][-1]["content"],
                      "The reopened draft accepted a read-only line count question and retained the original snapshot")
        finally:
            try:
                ui("close")
            finally:
                session = first


def run_supplemental():
    global backend, frontend
    ui("open", f"{origin}/events/new")
    ui("wait", "--text", "Build an RFx together")
    ident = cid()
    url = f"{origin}/api/rfx/conversations/{ident}"
    seed = {"title": "Isolated reopen fixture", "objective":"Audit continuity", "delivery_location":"Pune",
            "base_currency":"INR", "commercial_terms":"QA seed terms", "questionnaire":[
                {"question_code":"QA-EVIDENCE", "prompt":"Attach the independent quality certificate.", "mandatory":True}]}
    request = Request(f"{url}/draft", data=json.dumps(seed).encode(), method="PATCH", headers={"Content-Type":"application/json"})
    with urlopen(request, timeout=6) as response:
        assert response.status == 200
    ui("reload")
    ui("wait", "--text", "Build an RFx together")
    ui("find", "role", "button", "click", "--name", "Questionnaire")
    ui("wait", "--text", "Supplier questionnaire")
    info = ui("eval", "document.querySelector('input[type=checkbox]:checked') !== null")
    rec.check("P07 F15", info=="true" and get_draft(ident)["questionnaire"][0]["mandatory"],
              "Visible questionnaire editor showed a checked mandatory box matching the saved question after reload",
              data={"screenshot":shot("supplemental-questionnaire.png")})
    before = get_draft(ident)
    ui("fill", text_selector,"QA text line one")
    ui("press","Shift+Enter")
    value=ui("eval","document.querySelector('textarea').value.length")
    rec.check("P13", value==str(len("QA text line one\n")) and get_draft(ident)["messages"]==before["messages"],
              "Shift+Enter inserted a newline and did not submit the buyer text")
    ui("upload", "input[type=file]",str(BUYER))
    ui("wait","--text","Uploaded")
    attachment=get_draft(ident)["staged_attachments"][0]
    ui("fill", text_selector,"QA updated text after selecting attachment")
    rec.check("G08",get_draft(ident)["staged_attachments"][0]==attachment and not Path(calls_path).read_text(),
              "Changing composer text kept the staged attachment ID and invoked no model")
    ui("find","role","button","click","--name","Remove attachment")
    time.sleep(.3)
    assert not get_draft(ident)["staged_attachments"]
    ui("fill",text_selector,"")
    ui("upload","input[type=file]",str(BUYER))
    ui("wait","--text","Uploaded")
    rec.check("G01 G23", not get_draft(ident)["messages"] and not Path(calls_path).read_text(),
              "Empty composer uploaded a file without accepting a message or invoking the provider")
    ui("fill",text_selector,"QA prompt retained during outage")
    stop(backend)
    ui("click",send_selector)
    ui("wait","[role=alert]")
    alert=ui("get","text","[role=alert]")
    retained=ui("get","value",text_selector)=="QA prompt retained during outage"
    rec.check("A08",any(key in alert.lower() for key in ("backend","retry","try again","connection")),
              "Proxy-outage alert was inspected for a recovery instruction",data={"alert":alert,"composer_retained":retained,"screenshot":shot("backend-outage.png")},defect="QA-P5-08")
    backend=launch_backend()
    ready(f"http://127.0.0.1:{api_port}/api/health",backend)
    rec.check("A09 G24",retained and get_draft(ident)["staged_attachments"] and not get_draft(ident)["messages"],
              "Browser prompt and staged attachment survived the failed send; recovery found no duplicate or partial message")
    ui("open",f"{origin}/")
    ui("wait","--text","Isolated reopen fixture")
    interactive=ui("snapshot","-i","-u")
    rec.check("L09",ident in interactive or get_draft(ident)["event"]["id"] in interactive,
              "Saved RFx was listed but had no event-specific reopen control",data={"screenshot":shot("events-list.png")},defect="QA-P5-07")
    stop(frontend)
    frontend=launch_frontend()
    ready(f"{origin}/api/health",frontend)
    ui("open",f"{origin}/events/new")
    ui("wait","--text","Build an RFx together")
    rec.check("L07 P14",cid()==ident and substantive(get_draft(ident))==substantive(before),
              "Restarting the frontend process and navigating back in the same tab recovered the exact saved RFx")


def run_reopen_only():
    global session
    ui("open",f"{origin}/events/new")
    ui("wait",text_selector)
    ident = cid()
    request=Request(f"{origin}/api/rfx/conversations/{ident}/draft",
                    data=json.dumps({"title":"QA fresh browser recovery fixture"}).encode(),
                    method="PATCH",headers={"Content-Type":"application/json"})
    with urlopen(request,timeout=6) as response:
        assert response.status==200
    saved = get_draft(ident)
    first=session
    session=first+"-fresh"
    try:
        if REMEDIATION:
            ui("open",origin)
            ui("wait","--text",saved["event"]["title"])
            ui("find","role","link","click","--name","Open RFx")
        else:
            ui("open",f"{origin}/events/new")
        ui("wait",text_selector)
        title=ui("get","value","input[placeholder='Name this sourcing event']")
        reopened=title==saved["event"]["title"] and get_draft(ident)==saved
        rec.check("L06",reopened,
                  "Checked the original title and full draft after reopening from separate browser storage",
                  data={"same_saved_draft":reopened,
                        "screenshot":shot("reopen-fresh-browser.png")},defect="QA-P5-07")
    finally:
        try:
            ui("close")
        finally:
            session=first


def run_readiness_only():
    ui("open", f"{origin}/events/new")
    ui("wait", text_selector)
    ident = cid()
    lines = [
        {"line_code": code, "description": description, "requested_quantity": str(qty),
         "requested_uom": unit, "specifications": spec, "delivery_requirement": delivery}
        for _, _, (code, description, qty, unit, spec, delivery) in sheet_rows()
    ]
    seed = {
        "title": "Warehouse packaging RFQ", "objective": "Procure 30 SKUs for the warehouse packaging programme.",
        "delivery_location": "Gurugram, Bhiwandi and Hyderabad", "base_currency": "INR",
        "commercial_terms": "Annual estimate 1,200,000 pieces. Annual budget INR 4 crore. Contract duration 18 months. Net 60.",
        "response_deadline": "2099-12-15", "line_items": lines,
        "questionnaire": [
            {"question_code": "Q-01", "prompt": "Provide ISO 9001 evidence.", "mandatory": True},
            {"question_code": "Q-02", "prompt": "Provide quality test reports.", "mandatory": True},
            {"question_code": "Q-03", "prompt": "Can you provide physical samples?", "mandatory": True},
            {"question_code": "Q-04", "prompt": "Can you meet emergency orders?", "mandatory": True},
        ],
    }
    request = Request(f"{origin}/api/rfx/conversations/{ident}/draft", data=json.dumps(seed).encode(),
                      method="PATCH", headers={"Content-Type":"application/json"})
    with urlopen(request, timeout=10) as result:
        assert result.status == 200
    ui("reload")
    ui("wait", text_selector)
    before, after, elapsed = turn(
        ident, "Perform a final completeness review of the current RFQ. Validate procurement scope, commercial terms, "
        "contract duration, delivery locations, response deadline, all 30 procurement line items, technical specifications "
        "and supplier questionnaire. Identify missing mandatory information, inconsistencies or unresolved ambiguities. "
        "Do not modify the RFQ.",
    )
    answer = after["messages"][-1]["content"]
    numbers = answer.replace(",", "")
    unchanged = substantive(before) == substantive(after)
    rec.check("M08 M09", unchanged and "Publication is blocked" in answer and "pending assumptions" in answer
              and str(sum(int(line["requested_quantity"]) for line in lines)) in numbers and "1200000" in numbers,
              "Independent browser review preserved the RFx and acknowledged the pending approval and differing volume basis",
              data={"reply":answer,"unchanged":unchanged,"pending_count":len(after["pending_assumptions"]),
                    "screenshot":shot("readiness-review.png")},elapsed=elapsed,defect="QA-P5-10C")


def run_release_checks():
    global backend
    from urllib.error import HTTPError

    def api(path, method="GET", values=None):
        body = None if values is None else json.dumps(values).encode()
        request = Request(origin + "/api/rfx/conversations" + path, data=body, method=method,
                          headers={"Content-Type":"application/json"})
        try:
            with urlopen(request, timeout=8) as result:
                return result.status, json.load(result)
        except HTTPError as error:
            return error.code, json.load(error)

    def accepted(ident, previous):
        for attempt in range(25):
            current = get_draft(ident)
            if len(current["messages"]) == len(previous["messages"]) + 1 and current["messages"][-1]["role"] == "user":
                return current
            time.sleep(.15)
        raise RuntimeError("Buyer message did not enter processing")

    ui("open", origin+"/events/new")
    ui("wait", text_selector)
    ident=cid()
    before=get_draft(ident)
    ui("fill", text_selector, "Set the draft title to Release recovered title.")
    ui("click", send_selector)
    active=accepted(ident,before)
    rec.check("P02", ui("is","enabled",send_selector)=="false",
              "A saved buyer turn entered processing and the composer Send control was disabled")
    ui("reload")
    ui("wait", text_selector)
    result=wait_saved(ident,before)
    ui("reload")
    ui("wait", text_selector)
    rec.check("P15",cid()==ident and get_draft(ident)==result and result["event"]["title"]=="Release recovered title"
              and len(result["messages"])==2,
              "Reload during a delayed reply preserved one saved turn and the completed update was visible on a subsequent refresh")
    status, edited=api(f"/{ident}/draft","PATCH",{"objective":"Buyer-edited scope for this RFx."})
    ui("reload")
    ui("wait", text_selector)
    rec.check("P25",status==200 and ui("get","value","textarea[placeholder='What outcome should this RFx achieve?']")==edited["event"]["objective"] and
              get_draft(ident)["event"]["objective"]==edited["event"]["objective"] and
              get_draft(ident)["event"]["title"]==result["event"]["title"],
              "Manual API edit remained synchronized with the previously saved conversational title after browser reload")

    _, other=api("","POST")
    _, other=api(f"/{other['conversation_id']}/draft","PATCH",{"title":"Separate test RFx","objective":"Independent test scope."})
    left=f"{origin}/events/{edited['event']['id']}"
    right=f"{origin}/events/{other['event']['id']}"
    rendered=[]
    for route in (left,right,left,right):
        ui("open",route)
        ui("wait",text_selector)
        rendered.append(ui("get","value","input[placeholder='Name this sourcing event']"))
    rec.check("K10",rendered==[edited["event"]["title"],other["event"]["title"]]*2,
              "Repeated event-route switches displayed the correct saved draft for each RFx",data=rendered)
    ui("open",left)
    ui("wait",text_selector)
    ui("tab","new",left)
    ui("wait",text_selector)
    ui("fill","input[placeholder='Name this sourcing event']","First concurrent editor")
    ui("find","role","button","click","--name","Save scope")
    for attempt in range(25):
        if get_draft(ident)["event"]["title"]=="First concurrent editor": break
        time.sleep(.2)
    ui("tab","t1")
    ui("fill","input[placeholder='Name this sourcing event']","Second stale editor")
    ui("find","role","button","click","--name","Save scope")
    if CLOSING_DEFECTS:
        ui("wait","--text","Load saved draft")
    else:
        for attempt in range(20):
            if get_draft(ident)["event"]["title"]=="Second stale editor": break
            time.sleep(.2)
    saved=get_draft(ident)["event"]["title"]
    stale_edit_retained = ui("get","value","input[placeholder='Name this sourcing event']") == "Second stale editor"
    rec.check("L16",saved=="First concurrent editor" and stale_edit_retained,
              "Two tabs edited the same revision; the first edit remained saved and the stale edit stayed visible in its tab",
              data={"saved_title":saved,"stale_input_preserved":stale_edit_retained,
                    "screenshot":shot("stale-editor.png")},defect="QA-P5-06")

    ui("upload","input[type=file]",str(BUYER))
    ui("wait","--text","Uploaded")
    staged=get_draft(ident)["staged_attachments"][0]
    code,_=api(f"/{other['conversation_id']}/messages","POST",{"message":"Import these items","attachment_ids":[staged["id"]]})
    rec.check("N17",code==404 and not get_draft(other["conversation_id"])["messages"] and
              get_draft(ident)["staged_attachments"][0]["id"]==staged["id"],
              "Two owned test RFxs could not associate a staged upload across their record boundary",data={"http":code})
    requests = ui("network","requests")
    rec.check("N13",bool(requests) and "/api/" in requests and "api.openai.com" not in requests and "authorization:" not in requests.lower(),
              "Captured local browser network requests showed application API traffic and no direct provider call",
              data={"contains_local_api":"/api/" in requests})

    before=get_draft(ident)
    ui("fill",text_selector,"Import the attached buyer requirements.")
    ui("click",send_selector)
    accepted(ident,before)
    ui("reload")
    ui("wait",text_selector)
    result=wait_saved(ident,before)
    rows=reconcile(result)
    rec.check("I10",len(result["messages"])==len(before["messages"])+2
              and len(result["line_items"])==len(rows) and all(row["mapping_status"]=="matched" for row in rows),
              "Refresh during delayed import completed one turn and saved every canonical source row exactly once")

    ui("fill",text_selector,"Set the RFx title to Interrupted change.")
    ui("click",send_selector)
    current=accepted(ident,result)
    stop(backend)
    backend=launch_backend()
    ready(f"{origin}/api/health",frontend)
    persisted=get_draft(ident)
    if CLOSING_DEFECTS:
        ui("reload")
        ui("wait","--text","Retry saved message")
        ready_to_retry = persisted.get("retry_message_id") == current["messages"][-1]["id"]
        retry_button = shot("retry-after-restart.png")
        ui("find","role","button","click","--name","Retry saved message","--exact")
        completed = wait_saved(ident,result)
        rec.check("I09",ready_to_retry and substantive(persisted)==substantive(result)
                  and completed["messages"][-2]["id"]==current["messages"][-1]["id"]
                  and len(completed["messages"])==len(result["messages"])+2
                  and completed["event"]["title"]=="Interrupted change"
                  and completed["line_items"]==result["line_items"],
                  "The saved message became immediately retryable after restart and completed once with its original buyer ID",
                  data={"retry_button":retry_button,"draft_preserved":substantive(persisted)==substantive(result),
                        "buyer_message_id":completed["messages"][-2]["id"]},defect="QA-P5-14")
        return
    code,_=api(f"/{ident}/messages/retry","POST",{"buyer_message_id":current["messages"][-1]["id"]})
    rec.check("I09",substantive(persisted)==substantive(result) and code==200,
              "Restart mid-turn preserved the accepted draft; checked immediate saved-message recovery",
              data={"draft_preserved":substantive(persisted)==substantive(result),"retry_http":code},defect="QA-P5-14")


def run_tc503_checks():
    global backend

    def seed(ident, values):
        req = Request(f"{origin}/api/rfx/conversations/{ident}/draft", data=json.dumps(values).encode(),
                      method="PATCH", headers={"Content-Type":"application/json"})
        with urlopen(req, timeout=8) as response:
            return json.load(response)

    ui("open", f"{origin}/events/new")
    ui("wait", text_selector)
    ident = cid()
    saved = seed(ident, {
        "title": "Isolated TC-503 canonical control", "objective": "Source the buyer workbook's carton SKUs.",
        "delivery_location": "Gurugram, Bhiwandi and Hyderabad", "base_currency": "INR",
        "response_deadline": "2099-12-15T17:00:00+05:30",
        "commercial_terms": "Contract duration: 18 months. Net 60. GST and freight quoted separately.",
        "questionnaire": [{"question_code":"QA-ISO","prompt":"Provide ISO 9001 certification.","mandatory":True}],
    })
    ui("reload")
    ui("wait", text_selector)
    ui("upload", "input[type=file]", str(BUYER))
    ui("wait", "--text", "Uploaded")
    prompt = (
        "Import all 30 line items from the attached procurement requirement file into the current RFQ. "
        "Preserve the original item codes, descriptions, dimensions, quantities, units of measurement and technical specifications. "
        "Do not modify the existing commercial terms, delivery locations, contract duration or supplier questionnaire. "
        "Flag any missing or ambiguous information instead of making assumptions."
    )
    _, imported, elapsed = turn(ident, prompt)
    rows = reconcile(imported)
    write_reconciliation(rows)
    exact = sum(row["mapping_status"] == "matched" for row in rows)
    report = imported.get("requirement_import") or {}
    rec.check("H02 H03 H04 H05 H06 H07 H08 H38 H39 H40", exact == len(rows) == len(imported["line_items"])
              and same_unrelated(saved, imported, lines=True) and report.get("imported_count") == len(rows),
              f"Exact TC-503 prompt with the canonical control: {exact}/{len(rows)} exact rows and protected draft fields",
              data={"report":report,"actual_codes":[line["line_code"] for line in imported["line_items"]],
                    "screenshot":shot("canonical-import.png")},elapsed=elapsed)
    stop(backend)
    backend = launch_backend()
    ready(f"{origin}/api/health", frontend)
    ui("reload")
    ui("wait", text_selector)
    ret = get_draft(ident)
    rec.check("L04 L05 L08", cid() == ident and ret == imported,
              "Canonical control preserved exact draft, messages, source references and import report after refresh and backend restart")

    req = Request(f"{origin}/api/rfx/conversations", method="POST")
    with urlopen(req, timeout=8) as response:
        literal_id = json.load(response)["conversation_id"]
    literal = "Carton sizes are shown as <carton-size> and <outer-dimensions>."
    literal_draft = seed(literal_id, {"line_items":[{"line_code":"QA-LITERAL-01","description":literal}]})
    ui("open", f"{origin}/events/{literal_draft['event']['id']}")
    ui("wait", text_selector)
    ui("find", "role", "button", "click", "--name", "Line items")
    displayed = ui("get", "value", "input[placeholder='Buyer requirement']")
    exists_as_element = ui("eval", "document.querySelector('carton-size') !== null")
    rec.check("N11", displayed == literal and exists_as_element == "false",
              "The browser preserves the markup-like description literally as the input value and creates no matching DOM element",
              data={"literal_displayed":displayed==literal,"matching_dom_element":exists_as_element=="true",
                    "screenshot":shot("literal-description.png")})


if __name__=="__main__":
    with TemporaryDirectory(prefix="sourceiq-browser-exit-qa-", ignore_cleanup_errors=True) as work:
        api_port,ui_port=free_port(),free_port()
        origin=f"http://127.0.0.1:{ui_port}"
        env=os.environ.copy()
        env["DATABASE_URL"]="sqlite:///"+(Path(work)/"audit.db").as_posix()
        env["PYTHONDONTWRITEBYTECODE"]="1"
        env["SOURCEIQ_QA_CALLS"]=str(calls_path)
        env["SOURCEIQ_QA_CALL_LIMIT"]="4" if TC503_CHECKS else "36" if RELEASE_GATE else "1" if readiness_only else "12" if focused else "26"
        env["SOURCEIQ_QA_RELEASE_SIMULATED"]="1" if release_checks else "0"
        env["SOURCEIQ_VALIDATION_PORT"]=str(ui_port)
        env["SOURCEIQ_VALIDATION_CACHE"]=str(Path(work)/"vite-cache")
        env["SOURCEIQ_VALIDATION_PROXY"]=f"http://127.0.0.1:{api_port}"
        server = """
import asyncio, json, os, sys
from pathlib import Path
from time import perf_counter, sleep
from types import SimpleNamespace
from openai.resources.responses import Responses
import uvicorn
from app.main import app
path = Path(os.environ['SOURCEIQ_QA_CALLS'])
original = Responses.create
def provider(self,*a,**k):
    if os.environ['SOURCEIQ_QA_RELEASE_SIMULATED']=='1':
        sleep(6)
        schema=k['text']['format']['name']
        if schema=='rfx_attachment_intent':
            payload={'action':'import_requirements','message':'Isolated import delay.'}
        elif schema=='buyer_requirement_column_mapping':
            payload={'sheets':[{'sheet_id':1,'header_row':1,'item_code':1,'description':2,'quantity':3,'uom':4,'specifications':[5],'delivery_requirement':6,'review_reason':None}]}
        elif schema=='copilot_reply' and k.get('tool_choice')=='auto' and not any(isinstance(x,dict) and x.get('type')=='function_call_output' for x in k['input']):
            latest=next((x.get('content','') for x in reversed(k['input']) if isinstance(x,dict) and x.get('role')=='user'),'')
            title='Interrupted change' if latest=='Set the RFx title to Interrupted change.' else 'Release recovered title'
            return SimpleNamespace(output=[SimpleNamespace(type='function_call',name='update_rfx_draft',arguments=json.dumps({'title':title}),call_id='release-stub')],output_text='')
        else:
            payload={'message':'Isolated delayed reply.','assumptions':[],'clarifying_questions':[],'blocked_fields':[]}
        return SimpleNamespace(id='release-stub',status='completed',output=[],output_text=json.dumps(payload))
    if len(path.read_text().splitlines()) >= int(os.environ['SOURCEIQ_QA_CALL_LIMIT']):
        raise RuntimeError('Browser live provider call budget exhausted')
    start = perf_counter()
    result = original(self,*a,**k)
    usage = result.usage
    with path.open('a',encoding='utf-8') as log:
        print(json.dumps(dict(id=result.id, model=result.model, status=result.status,
            input_tokens=getattr(usage,'input_tokens',0), output_tokens=getattr(usage,'output_tokens',0),
            cached_tokens=getattr(getattr(usage,'input_tokens_details',None),'cached_tokens',0),
            seconds=round(perf_counter()-start,3), schema=k.get('text',{}).get('format',{}).get('name'))),file=log)
    return result
Responses.create=provider
@app.middleware('http')
async def observe(request,call_next):
    if request.method=='POST' and request.url.path.endswith('/attachments'):
        await asyncio.sleep(2)
    return await call_next(request)
uvicorn.run(app,host='127.0.0.1',port=int(sys.argv[1]),log_level='warning')
"""
        vite = """
import { createServer } from 'vite';
const server = await createServer({
  configLoader:'runner', cacheDir:process.env.SOURCEIQ_VALIDATION_CACHE,
  server:{host:'127.0.0.1',port:Number(process.env.SOURCEIQ_VALIDATION_PORT),strictPort:true,
    proxy:{'/api':{target:process.env.SOURCEIQ_VALIDATION_PROXY,changeOrigin:true}}}
});
await server.listen();
"""
        def launch_backend():
            return subprocess.Popen([sys.executable,"-c",server,str(api_port)],cwd=ROOT/"backend",env=env)
        def launch_frontend():
            return subprocess.Popen([node,"--input-type=module","-e",vite],cwd=ROOT/"frontend",env=env)
        backend=frontend=None
        try:
            backend=launch_backend()
            ready(f"http://127.0.0.1:{api_port}/api/health",backend)
            frontend=launch_frontend()
            ready(f"{origin}/api/health",frontend)
            rec.check("A04",True,"Isolated Vite UI proxy served the actual backend API health route")
            if TC503_CHECKS:
                run_tc503_checks()
            elif release_checks:
                run_release_checks()
            elif readiness_only:
                run_readiness_only()
            elif reopen_only:
                run_reopen_only()
            elif supplemental:
                run_supplemental()
            else:
                run()
        except (RuntimeError, AssertionError, subprocess.TimeoutExpired, URLError) as error:
            rec.check([], "Blocked", f"Browser run did not finish: {type(error).__name__}: {str(error)[:700]}")
            raise
        finally:
            try:
                ui("close")
            except (RuntimeError,subprocess.TimeoutExpired):
                pass
            try:
                stop(frontend)
            finally:
                stop(backend)
