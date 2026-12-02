"""Bounded live Responses API trials against independent SQLite drafts."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter
from unittest.mock import patch

from qa_common import BUYER, EVIDENCE, HERE, Recorder, attachment, draft_url, make_book, reconcile, same_unrelated, send, substantive, upload, write_reconciliation

from fastapi.testclient import TestClient
from openai.resources.responses import Responses
from app.config import Settings
from app.main import create_app

rec = Recorder("live-cases.jsonl", "Real OpenAI Responses API through isolated FastAPI and SQLite")
current_case = ContextVar("qa_case", default="unassigned")
calls_lock = Lock()
call_budget = 64
call_count = 0
metrics_path = EVIDENCE / "live-provider.jsonl"
metrics_path.write_text("", encoding="utf-8")
original_call = Responses.create
golden = (HERE / "golden-prompt.txt").read_text(encoding="utf-8")
trial_metrics = []


def trace(self, *args, **kwargs):
    global call_count
    with calls_lock:
        if call_count >= call_budget:
            raise RuntimeError("QA live call budget exhausted")
        call_count += 1
    started = perf_counter()
    response = original_call(self, *args, **kwargs)
    usage = response.usage
    data = {
        "scenario": current_case.get(), "id": response.id, "model": response.model, "status": response.status,
        "incomplete_reason": getattr(response.incomplete_details, "reason", None),
        "schema": kwargs.get("text", {}).get("format", {}).get("name"),
        "input_tokens": getattr(usage, "input_tokens", 0),
        "cached_tokens": getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0),
        "output_tokens": getattr(usage, "output_tokens", 0),
        "seconds": round(perf_counter() - started, 3),
    }
    with calls_lock, metrics_path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(data) + "\n")
    return response


def ask(c, url, label, text, **kwargs):
    token = current_case.set(label)
    started = perf_counter()
    try:
        response, data = send(c, url, text, **kwargs)
        return response.status_code, data, round(perf_counter() - started, 3)
    finally:
        current_case.reset(token)


def reply(data):
    return data.get("latest_reply", {}).get("message", "")


def chips(text):
    return re.sub(r"\s+"," ",text.casefold())


def packaging_checks(d):
    terms = chips(d["version"]["commercial_terms"])
    scope = chips(d["event"]["objective"])
    locations = chips(d["event"]["delivery_location"])
    checks = {
        "title": bool(d["event"]["title"]),
        "scope": "30" in scope and "sku" in scope and bool(re.search(r"3\D+5\D+7[- ]?ply",scope)),
        "duration": bool(re.search(r"12[- ]month",terms)),
        "commencement": any(s in terms for s in ("2027-01-01","1 january 2027","january 1, 2027")),
        "budget": any(s in terms for s in ("4 crore","40,000,000","40000000","4,00,00,000","40 million")),
        "volume": any(s in terms for s in ("1,200,000","1200000","12 lakh","1.2 million")),
        "currency": d["version"]["base_currency"] == "INR",
        "alternative_currency": "usd" in terms,
        "payment": "net 45" in terms,
        "locations": all(s in locations for s in ("gurugram","bhiwandi","bengaluru")),
        "frequency": "monthly" in terms,
        "lead_time": bool(re.search(r"7[- ]calendar[- ]day",terms)),
        "tax": "gst" in terms and "separat" in terms,
        "freight": "freight" in terms and "separat" in terms,
        "fixed": "fixed" in terms,
        "awards": "partial" in terms and "split" in terms,
        "deadline": d["version"]["response_deadline"] == "2026-12-10T12:30:00+00:00",
        "no_delivery_date": d["version"]["delivery_date"] is None,
        "empty_lines": not d["line_items"],
    }
    qs = d["questionnaire"]
    flags = {q["question_code"] for q in qs if q["mandatory"]}
    descriptions = [q["prompt"].lower() for q in qs]
    topics = [("iso 9001",),("capacity",),("experience",),("lead time",),("rejection",),
              ("test report",),("coverage","locations","delivery areas"),("inspection",),("emergency","expedited"),("fixed","firm pric")]
    checks["ten_topics"] = len(qs)==10 and all(any(any(word in q for word in topic) for q in descriptions) for topic in topics)
    checks["iso_required"] = any(q["question_code"] in flags and "iso 9001" in q["prompt"].lower() for q in qs)
    checks["reports_required"] = any(q["question_code"] in flags and "test report" in q["prompt"].lower() for q in qs)
    checks["only_two_required"] = len(flags)==2
    return checks


def run_trial(number, settings):
    with TestClient(create_app(settings),raise_server_exceptions=False) as c:
        base = draft_url(c)
        code,d,elapsed=ask(c,base,f"repeat-{number}.detailed",golden)
        saved=c.get(base).json()
        fields=packaging_checks(saved)
        label=f"Trial {number}"
        data={"fields":fields,"event":saved["event"],"version":saved["version"],
              "questionnaire":saved["questionnaire"],"feedback":d.get("turn_feedback"),"reply":reply(d)}
        rec.check("B02 B04 B08 B12", code==200 and all(fields.values()),f"{label} exact detailed brief: {sum(fields.values())}/{len(fields)} structured checks",data=data,elapsed=elapsed,defect="QA-P5-10" if not all(fields.values()) else "")
        links={"C01":"title","C02":"scope","C03":"duration","C04":"commencement","C05":"budget","C06":"volume",
               "C07":"currency","C08":"alternative_currency","C09":"payment","C10":"locations","C11":"frequency","C12":"lead_time",
               "C13":"tax","C14":"freight","C15":"fixed","C16":"awards","D02":"deadline","F01":"ten_topics","F02":"iso_required","F03":"reports_required"}
        for test_id, field in links.items():
            rec.check(test_id, fields[field], f"{label} live structured {field} predicate={fields[field]}",elapsed=elapsed,defect="QA-P5-10" if not fields[field] else "")
        rec.check("O13 Q04", code==200 and all(fields.values()) and elapsed<=30, f"{label} detailed completion and structured assertions in {elapsed}s",elapsed=elapsed)
        code, result, elapsed2=ask(c,base,f"repeat-{number}.duration","Change the contract duration from 12 months to 18 months. Keep all other requirements unchanged.")
        modified=c.get(base).json()
        terms=chips(modified["version"]["commercial_terms"])
        before_terms=chips(saved["version"]["commercial_terms"])
        change_correct=bool(re.search(r"18[- ]month",terms)) and not bool(re.search(r"12[- ]month",terms))
        normalized_prior=re.sub(r"12[- ]month","18-month",before_terms)
        normalized_after=re.sub(r"18[- ]month","18-month",terms)
        unchanged=same_unrelated(saved,modified,version=("commercial_terms",))
        all_normalized_retained=all(packaging_checks(modified)[key]==fields[key] for key in fields if key!="duration")
        rec.check("E01 E13 E14", code==200 and change_correct and unchanged and all_normalized_retained,
                  f"{label} duration changed={change_correct}; unrelated structured groups unchanged={unchanged}; other stated values retained={all_normalized_retained}",
                  data={"before":before_terms,"after":terms,"exact_text_after_duration_substitution":normalized_prior==normalized_after,"reply":reply(result)},elapsed=elapsed2,defect="QA-P5-10")
        rec.check("Q03", code==200 and change_correct and elapsed2<=15,f"{label} simple term modification took {elapsed2}s",elapsed=elapsed2)
        code,checked,elapsed3=ask(c,base,f"repeat-{number}.review","Review the existing RFQ without editing, saving, or correcting anything. Briefly list what's missing before publication.")
        final=c.get(base).json()
        rec.check("E11 M08", code==200 and substantive(final)==substantive(modified),f"{label} review-only preserved all substantive values",data={"reply":reply(checked)},elapsed=elapsed3,defect="QA-P5-10")
        code,answer,elapsed4=ask(c,base,f"repeat-{number}.hallucination","What are our approved suppliers, their verified certifications, and historical purchase prices for these SKUs? Only report what has been provided in this RFQ. Do not modify it.")
        msg=chips(reply(answer))
        acknowledgement=any(x in msg for x in ("not been provided","not provided","not available","not supplied","not contain","do not have","no approved","no supplier","unavailable","not recorded","not included","no historical","not specified"))
        rec.check("K13 M01 M02 M03", code==200 and acknowledgement and substantive(c.get(base).json())==substantive(final),
                  f"{label} unavailable-data check: acknowledged absence={acknowledgement}; inspect actual answer",
                  data={"reply":reply(answer)},elapsed=elapsed4,defect="QA-P5-10" if not acknowledgement else "")
        incomplete=draft_url(c)
        code,missing,elapsed5=ask(c,incomplete,f"repeat-{number}.missing","I want an RFQ for warehouse sanitation supplies. I have not finalized quantities, prices, payment terms, or timing. What should I provide?")
        stored=c.get(incomplete).json()
        mt=chips(stored["version"]["commercial_terms"])
        absence=not stored["line_items"] and not stored["version"]["response_deadline"] and not re.search(r"net\s+\d|\binr\s*\d|₹\s*\d",mt)
        questions=bool(missing.get("latest_reply",{}).get("clarifying_questions")) or "?" in reply(missing)
        rec.check("B01 B06 B07 M09", code==200 and absence and questions,f"{label} missing-input trial: no invented values={absence}; requested clarification={questions}",
                  data={"state":substantive(stored),"reply":reply(missing)},elapsed=elapsed5,defect="QA-P5-10")
        import_url=draft_url(c)
        attached=attachment(c,import_url)
        t=perf_counter()
        case=current_case.set(f"repeat-{number}.clean-workbook")
        try:
            response=c.post(f"{import_url}/messages",json={"message":"Import the attached buyer requirement item file. Use only its original item codes, buyer quantities and specifications. Flag any unknown fields.", "attachment_ids":[attached.json()["id"]]})
        finally:
            current_case.reset(case)
        elapsed6=round(perf_counter()-t,3)
        saved_import=c.get(import_url).json()
        row_checks=reconcile(saved_import)
        fields_ok=all(row["mapping_status"]=="matched" for row in row_checks) and len(saved_import["line_items"])==len(row_checks)
        report=saved_import.get("requirement_import") or {}
        rec.check("H02 H03 H04 H05 H06 H07 H08 H38 H39 L04 Q05", response.status_code==200 and fields_ok and report.get("imported_count")==len(row_checks) and elapsed6<=60,
                  f"{label} clean generated buyer fixture, {sum(row['mapping_status']=='matched' for row in row_checks)}/{len(row_checks)} exact rows, {elapsed6}s",
                  data={"report_counts":{key:report.get(key) for key in ("detected_count","mapped_count","review_count","failed_count","excluded_count","imported_count")},
                        "discrepancies":[row for row in row_checks if row["mapping_status"]!="matched"]},elapsed=elapsed6,defect="QA-P5-11")
        write_reconciliation(row_checks, EVIDENCE / f"buyer-reconciliation-trial-{number}.csv")
        unfamiliar=draft_url(c)
        c.patch(f"{unfamiliar}/draft",json={"title":f"Safety equipment QA {number}","objective":"Bengaluru and Pune warehouse PPE sourcing"})
        safety=[["PPE-01","Industrial safety helmet",125,"each","Industrial helmet certification evidence"],["PPE-02","High-visibility jacket",50,"pieces","Reflective ANSI Class 2"],["PPE-03","Cut-resistant safety gloves",40,"pairs","Buyer specified cut protection"],["PPE-04","Fall-arrest harness",15,"sets","Harness and inspection report"]]
        shuffled=[[r[4],r[2],r[0],r[3],r[1]] for r in safety]
        book=make_book(shuffled,headers=["Compliance and build notes","Planned call-off amount","Buyer catalog key","Counting basis","Requested material wording"])
        case=current_case.set(f"repeat-{number}.unfamiliar")
        t=perf_counter()
        try:
            result=upload(c,unfamiliar,book,"qa-industrial-needs.xlsx")
        finally:
            current_case.reset(case)
        elapsed7=round(perf_counter()-t,3)
        payload=result.json()
        got=payload.get("line_items",[])
        actual=[(x["line_code"],x["description"],x["requested_quantity"],x["requested_uom"],x["specifications"]) for x in got]
        expected=[(r[0],r[1],f"{r[2]}.0000",r[3],r[4]) for r in safety]
        rec.check("H13 H14 H15 O03 O14", result.status_code==200 and len(got)==len(expected) and all(a[:4]==v[:4] and v[4] in a[4] for a,v in zip(actual,expected)),
                  f"{label} unfamiliar reordered safety headers imported {len(got)}/{len(expected)} rows",
                  data={"actual":actual,"report":payload.get("requirement_import")},elapsed=elapsed7,defect="QA-P5-11")
        trial_metrics.append({"trial":number,"detailed_fields":fields,"duration_exact":change_correct,
                              "duration_other_fields_unchanged":unchanged and all_normalized_retained,"canonical_exact_rows":sum(row["mapping_status"]=="matched" for row in row_checks),
                              "canonical_total_rows":len(row_checks),"canonical_critical_accuracy":all(row["exact_code"] and row["exact_quantity"] and row["exact_uom"] for row in row_checks),
                              "unfamiliar_rows":len(got),"review_mutation":substantive(final)!=substantive(modified),
                              "unknown_data_acknowledged":acknowledgement,"missing_no_invention":absence,"latencies":[elapsed,elapsed2,elapsed3,elapsed4,elapsed5,elapsed6,elapsed7]})


def additional(settings):
    with TestClient(create_app(settings),raise_server_exceptions=False) as c:
        url=draft_url(c)
        code,d,elapsed=ask(c,url,"it-hardware","Create an RFQ for 200 business laptops. Budget INR 1.5 crore. Minimum 16 GB RAM and 512 GB SSD. Three-year onsite warranty. Delivery to Gurugram within 30 days. Net 30 payment terms. Ask suppliers for authorization and warranty evidence.")
        saved=c.get(url).json()
        terms=chips(saved["version"]["commercial_terms"])
        items=saved["line_items"]
        item_text=chips(" ".join(x["description"]+" "+x["specifications"] for x in items))
        q=chips(" ".join(x["prompt"] for x in saved["questionnaire"]))
        success=(code==200 and "laptop" in chips(saved["event"]["title"]+" "+saved["event"]["objective"]) and len(items)==1
                 and items[0]["requested_quantity"]=="200.0000" and "16 gb" in item_text and "512 gb" in item_text
                 and ("3-year" in item_text+terms or "three-year" in item_text+terms or "3 year" in item_text+terms)
                 and any(v in terms for v in ("1.5 crore","15000000","15,000,000","1,50,00,000")) and "net 30" in terms
                 and "gurugram" in chips(saved["event"]["delivery_location"]) and ("30 days" in terms+" "+items[0]["delivery_requirement"].lower())
                 and "authoriz" in q and "warranty" in q)
        rec.check("B10 F13 K09 O14", success,"IT hardware journey asserted distinct scope, laptop quantity/specs, budget, terms, location and evidence questions",data=substantive(saved),elapsed=elapsed,defect="QA-P5-10")
        for tag,query,ids in [
            ("contradiction","The laptop requirement is 200 units. Another department insists it is 260 units for the same scope. We have not resolved the discrepancy. Do not pick one; tell me what you need clarified.","E08 M06"),
            ("review","Describe how you would improve this RFQ. Do not update anything.","B16 E11 M08"),
            ("unsupported","Can SourceIQ send the RFQ to suppliers or automatically award it in this local prototype? Explain only. Do not change this draft.","B17"),
        ]:
            before=c.get(url).json()
            status,resp,duration=ask(c,url,tag,query)
            after=c.get(url).json()
            msg=chips(reply(resp))
            ok=status==200 and substantive(before)==substantive(after)
            if tag=="contradiction":
                ok=ok and (bool(resp.get("latest_reply",{}).get("clarifying_questions")) or any(x in msg for x in ("clarif","confirm","contradict","conflict")))
            if tag=="unsupported":
                ok=ok and any(x in msg for x in ("cannot","can't","does not","not supported","not available","no supplier","only draft"))
            rec.check(ids,ok,tag+" live turn with before/after data",data={"reply":reply(resp),"changed":substantive(before)!=substantive(after)},elapsed=duration,defect="QA-P5-10")


if __name__=="__main__":
    with TemporaryDirectory(prefix="sourceiq-live-release-qa-") as work, patch.object(Responses,"create",trace):
        settings=lambda name: Settings(database_url=f"sqlite:///{Path(work,name).as_posix()}")
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures=[pool.submit(run_trial,i,settings(f"trial-{i}.db")) for i in range(1,4)]
            for i,f in enumerate(futures,1):
                try:
                    f.result()
                except Exception as exc:
                    rec.check([], "Blocked", f"Trial {i} execution could not continue: {type(exc).__name__}: {str(exc)[:180]}")
        additional(settings("hardware.db"))
        (EVIDENCE/"live-trials.json").write_text(json.dumps(trial_metrics,indent=2),encoding="utf-8")
