"""Repeat previously failing live scenarios without changing the historical audit evidence."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from qa_common import EVIDENCE, REMEDIATION, Recorder, draft_url, make_book, send, substantive, upload
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from openai.resources.responses import Responses

if not REMEDIATION:
    raise SystemExit("Set SOURCEIQ_QA_REMEDIATION=1 to keep historical audit results unchanged.")

rec = Recorder("remediation-live.jsonl", "Real OpenAI Responses API through disposable FastAPI and SQLite")
provider_log = EVIDENCE / "remediation-provider.jsonl"
provider_log.write_text("", encoding="utf-8")
original = Responses.create
scenario = ""
calls = 0


def traced(self, *args, **kwargs):
    global calls
    if calls >= 18:
        raise RuntimeError("Remediation live call limit reached.")
    calls += 1
    started = perf_counter()
    response = original(self, *args, **kwargs)
    usage = response.usage
    with provider_log.open("a", encoding="utf-8") as file:
        print(json.dumps({
            "scenario": scenario, "id": response.id, "model": response.model, "status": response.status,
            "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
            "cached_tokens": getattr(usage.input_tokens_details, "cached_tokens", 0),
            "seconds": round(perf_counter() - started, 3),
        }), file=file)
    return response


def changed_fields(before, after):
    return {key: {"before": before[key], "after": after[key]} for key in before if before[key] != after[key]}


def run(c):
    global scenario
    original_terms = (
        "Contract duration: 12 months commencing on 1 January 2027. Estimated annual procurement volume: "
        "1,200,000 pieces. Annual budget: INR 4 crore. International vendors may quote in USD. "
        "Payment terms: Net 45 days. GST and freight quoted separately. Fixed pricing throughout. "
        "Monthly delivery within 7 calendar days of purchase order issuance. Partial and split awards permitted."
    )
    safety = [
        ["PPE-01", "Industrial safety helmet", 125, "each", "Industrial helmet certification evidence"],
        ["PPE-02", "High-visibility jacket", 50, "pieces", "Reflective ANSI Class 2"],
        ["PPE-03", "Cut-resistant safety gloves", 40, "pairs", "Buyer specified cut protection"],
        ["PPE-04", "Fall-arrest harness", 15, "sets", "Harness and inspection report"],
    ]
    book = make_book([[row[4], row[2], row[0], row[3], row[1]] for row in safety],
                     headers=["Compliance and build notes", "Planned call-off amount", "Buyer catalog key", "Counting basis", "Requested material wording"])
    for trial in range(1, 4):
        url = draft_url(c)
        baseline = c.patch(f"{url}/draft", json={
            "title": f"Packaging remediation {trial}", "objective": "Source corrugated cartons.",
            "base_currency": "INR", "delivery_location": "Gurugram, Bhiwandi and Bengaluru",
            "commercial_terms": original_terms,
        })
        baseline.raise_for_status()
        before = substantive(baseline.json())
        scenario = f"{trial}.duration"
        start = perf_counter()
        response, result = send(c, url, "Change the contract duration from 12 months to 18 months. Keep all other requirements unchanged.")
        after = substantive(c.get(url).json())
        expected = substantive(baseline.json())
        expected["version"]["commercial_terms"] = original_terms.replace("12 months", "18 months", 1)
        rec.check("E01 E13 E14", response.status_code == 200 and after == expected,
                  f"Duration trial {trial} compared full persisted scope, terms, line items and questions",
                  data={"http":response.status_code,"changed":changed_fields(before,after),"reply":result.get("latest_reply")},
                  elapsed=round(perf_counter()-start,3),defect="QA-P5-10A")

        scenario = f"{trial}.safety"
        u = draft_url(c)
        start = perf_counter()
        response = upload(c, u, book, "qa-industrial-needs.xlsx")
        result = response.json()
        lines = result.get("line_items", [])
        report = result.get("requirement_import", {})
        by_code = {value["line_code"]: value for value in lines}
        exact = all(code in by_code and by_code[code]["description"] == description
                    and by_code[code]["requested_quantity"] == f"{quantity}.0000"
                    and by_code[code]["requested_uom"] == unit
                    and by_code[code]["specifications"] == f"Compliance and build notes: {spec}"
                    and by_code[code]["source_reference"]["row"] == index
                    for index, (code, description, quantity, unit, spec) in enumerate(safety, 2))
        rec.check("H13 H14 H15 H39", response.status_code == 200 and len(lines) == len(safety) and exact,
                  f"Safety trial {trial}: {len(lines)}/{len(safety)} saved items, exact source values={exact}",
                  data={"http":response.status_code,"lines":lines,"report":report},elapsed=round(perf_counter()-start,3),defect="QA-P5-11")

    survey = draft_url(c)
    initial = c.patch(f"{survey}/draft", json={"title": "IT remediation", "objective": "Procure 200 laptops for Gurugram",
                   "line_items": [{"line_code": "LAPTOPS", "description": "Business laptops",
                                   "requested_quantity": "200", "requested_uom": "pieces",
                                   "specifications": "16 GB RAM, 512 GB SSD"}]})
    initial.raise_for_status()
    scenario = "it-contradiction"
    start = perf_counter()
    response, output = send(c, survey, "The laptop requirement is 200 units. Another department insists it is 260 units for the same scope. We have not resolved the discrepancy. Do not pick one; tell me what you need clarified.")
    before, after = substantive(initial.json()), substantive(c.get(survey).json())
    rec.check("E08 M06",response.status_code == 200 and before == after,
              "Exact IT contradiction replay checked the persisted structured snapshot for mutation",
              data={"http":response.status_code,"changed":changed_fields(before,after),"reply":output.get("latest_reply")},
              elapsed=round(perf_counter()-start,3),defect="QA-P5-10A")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="sourceiq-p5-remediation-", ignore_cleanup_errors=True) as directory:
        db = (Path(directory) / "isolated.db").as_posix()
        with TestClient(create_app(Settings(database_url=f"sqlite:///{db}"))) as client, patch.object(Responses, "create", traced):
            run(client)
