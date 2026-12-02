"""Live Responses QA for an unresolved and then buyer-confirmed synthetic quantity."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from audit_api import line, save_draft
from audit_inventory import EVIDENCE


def run(folder):
    path = EVIDENCE / "live-quantity-evidence.jsonl"
    path.write_text("", encoding="utf-8")
    actual = Settings()
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(folder / 'quantity.db').as_posix()}",
                        openai_api_key=actual.openai_api_key, openai_model=actual.openai_model)

    def output(ids, status, text, started, notes=""):
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(dict(ids=ids.split(), status=status, actual=text, duration=round(perf_counter()-started, 3),
                                      fixture="Isolated IT quantities, live configured OpenAI model", method="API and real Responses provider", notes=notes)) + "\n")

    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        url, before, _ = save_draft(client, "Synthetic laptop quantity validation", [line("LT-01", "Business laptop", 200, specs="16 GB RAM and 512 GB SSD")], "Net 30. Delivery within 30 days.")
        started = perf_counter()
        first = client.post(url + "/messages", json={"message": "I have conflicting quantities for LT-01: 100 laptops and 160 laptops. I have not decided whether either number is annual or covers the full term. Do not pick one or modify the draft; tell me what you need clarified."})
        if first.status_code != 200:
            output("B19 B20 B21", "Blocked", f"Live quantity request returned HTTP {first.status_code}; no model outcome was asserted.", started)
            return
        draft = client.get(url).json()
        answer = draft["messages"][-1]["content"]
        markers = answer.lower()
        unsolicited = draft["line_items"] != before["line_items"] or draft["version"]["commercial_terms"] != before["version"]["commercial_terms"]
        output("B19 B20", "Fail" if unsolicited or not ("annual" in markers and ("confirm" in markers or "clarif" in markers or "?" in markers)) else "Pass",
               f"Conflicting requirements retained the accepted SKU and terms={not unsolicited}. Actual answer: {answer}", started)
        started = perf_counter()
        second = client.post(url + "/messages", json={"message": "I confirm LT-01 should be 160 laptops per year. Update only its requested quantity to 160 and preserve all other terms, locations, and questionnaire fields."})
        saved = client.get(url).json()
        after = saved["line_items"][0] if len(saved["line_items"]) == 1 else {}
        valid = after.get("line_code") == "LT-01" and float(after.get("requested_quantity") or 0) == 160 and saved["event"] == draft["event"] and saved["version"]["commercial_terms"] == draft["version"]["commercial_terms"] and saved["questionnaire"] == draft["questionnaire"]
        output("B21", "Pass" if second.status_code == 200 and valid else "Fail", f"Confirmation HTTP {second.status_code}; saved SKU {after.get('line_code')}, requested quantity {after.get('requested_quantity')}; narrow update and preserved other fields={valid}.", started)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="sourceiq-live-quantity-", ignore_cleanup_errors=True) as directory:
        run(Path(directory))
