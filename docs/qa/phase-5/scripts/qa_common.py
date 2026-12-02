"""Evidence helpers for QA only. The running application's code is not patched on disk."""
import csv
import json
import os
import sys
from contextlib import closing
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
QA = HERE.parent
ROOT = HERE.parents[3]
BACKEND = ROOT / "backend"
REMEDIATION = os.environ.get("SOURCEIQ_QA_REMEDIATION") == "1"
RELEASE_GATE = os.environ.get("SOURCEIQ_QA_RELEASE_GATE") == "1"
TC503_CHECKS = os.environ.get("SOURCEIQ_QA_TC503") == "1"
CLOSING_DEFECTS = os.environ.get("SOURCEIQ_QA_CLOSING_DEFECTS") == "1"
CHECKPOINT = os.environ.get("SOURCEIQ_QA_CHECKPOINT") == "1"
EVIDENCE = QA / "evidence"
if CHECKPOINT:
    EVIDENCE /= "checkpoint"
    replay = os.environ.get("SOURCEIQ_QA_CHECKPOINT_REPLAY")
    if replay in {"1", "2", "3"}:
        EVIDENCE /= {"1": "final-replay", "2": "deletion-replay", "3": "closure-replay"}[replay]
elif CLOSING_DEFECTS:
    EVIDENCE /= "closing-defects"
elif TC503_CHECKS:
    EVIDENCE /= "tc503"
elif RELEASE_GATE:
    EVIDENCE /= "release-gate"
    if os.environ.get("SOURCEIQ_QA_RELEASE_RERUN") == "1":
        EVIDENCE /= "corrected"
    elif os.environ.get("SOURCEIQ_QA_RELEASE_RERUN") == "2":
        EVIDENCE /= "deadline-guard"
elif REMEDIATION:
    EVIDENCE /= "remediation"
BUYER = BACKEND / "fixtures/buyer_requirements/SYN-BUYER-30_requirements.xlsx"
SUPPLIER = BACKEND / "fixtures/source_documents/SYN-01_aster_vale_quotation.xlsx"
sys.path.insert(0, str(BACKEND))

from openpyxl import Workbook, load_workbook


class Recorder:
    def __init__(self, filename, method):
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        self.method = method
        self.path = EVIDENCE / filename
        self.path.write_text("", encoding="utf-8")
        self.t0 = perf_counter()

    def check(self, ids, value, actual, *, data=None, elapsed=None, defect="", method=None):
        status = ("Pass" if value else "Fail") if isinstance(value, bool) else value
        if isinstance(ids, str):
            ids = ids.split()
        event = {
            "ids": ids, "status": status, "actual": actual, "data": data,
            "method": method or self.method, "duration_seconds": elapsed,
            "elapsed_run_seconds": round(perf_counter() - self.t0, 3), "defect": defect,
        }
        with self.path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(event, default=str, ensure_ascii=True) + "\n")
        print(status, ",".join(ids), actual, flush=True)


def make_book(rows, headers=None, title=None, add_summary=False, extra_sheet=False):
    book = Workbook()
    sheet = book.active
    sheet.title = "QA Requirements"
    if extra_sheet:
        sheet.title = "Instructions"
        sheet.append(["Buyer notes for the QA run."])
        sheet = book.create_sheet("QA Requirements")
    if title:
        sheet.append([title])
    sheet.append(headers or ["Item code", "Description", "Quantity", "UOM", "Technical specifications"])
    for row in rows:
        sheet.append(row)
    if add_summary:
        sheet.append(["Grand Total", None, 9000])
    b = BytesIO()
    book.save(b)
    book.close()
    return b.getvalue()


def sheet_rows(path=BUYER):
    with closing(load_workbook(path, read_only=True, data_only=True)) as book:
        return [(book.active.title, index, row) for index, row in enumerate(book.active.values, 1) if index > 1 and any(row)]


def reconcile(draft, path=BUYER):
    rows = sheet_rows(path)
    by_code = {x["line_code"]: x for x in draft["line_items"]}
    results = []
    for sheet, number, (code, description, qty, uom, spec, delivery) in rows:
        line = by_code.get(code, {})
        reference = line.get("source_reference") or {}
        flags = {
            "exact_code": line.get("line_code") == code,
            "exact_description": line.get("description") == description,
            "exact_quantity": line.get("requested_quantity") is not None and Decimal(line["requested_quantity"]) == Decimal(str(qty)),
            "exact_uom": line.get("requested_uom") == uom,
            "traceable": reference.get("row") == number and reference.get("worksheet") == sheet and reference.get("filename") == path.name,
            "exact_specification": line.get("specifications") == spec,
            "exact_delivery": line.get("delivery_requirement") == delivery,
        }
        results.append({
            "source_filename": path.name, "worksheet": sheet, "source_row": number, "source_item_code": code,
            "imported_item_code": line.get("line_code"), "source_quantity": qty, "imported_quantity": line.get("requested_quantity"),
            "source_uom": uom, "imported_uom": line.get("requested_uom"),
            "technical_specification_comparison": "exact" if flags["exact_specification"] else "mismatch or absent",
            "mapping_status": "matched" if all(flags.values()) else "mismatch or absent",
            "discrepancy_details": ", ".join(field for field, matches in flags.items() if not matches),
            **flags,
        })
    return results


def write_reconciliation(rows, path=None):
    if path is None:
        path = EVIDENCE / "golden-import-reconciliation.csv" if REMEDIATION or RELEASE_GATE or TC503_CHECKS or CLOSING_DEFECTS or CHECKPOINT else QA / "PHASE_5_IMPORT_RECONCILIATION.csv"
    keys = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def csv_bytes(rows):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def draft_url(client):
    response = client.post("/api/rfx/conversations")
    response.raise_for_status()
    return f"/api/rfx/conversations/{response.json()['conversation_id']}"


def send(client, url, text, **extra):
    response = client.post(f"{url}/messages", json={"message": text, **extra})
    return response, response.json()


def attachment(client, url, content=None, filename=None):
    return client.post(f"{url}/attachments", files={"file": (filename or BUYER.name, content if content is not None else BUYER.read_bytes())})


def upload(client, url, content, name="qa-requirements.xlsx"):
    return client.post(f"{url}/import", files={"file": (name, content)})


def substantive(draft):
    return {key: draft[key] for key in ("event", "version", "line_items", "questionnaire")}


def same_unrelated(before, after, *, event=(), version=(), lines=False, questionnaire=False):
    return (
        all(value == after["event"][key] for key, value in before["event"].items() if key not in event)
        and all(value == after["version"][key] for key, value in before["version"].items() if key not in version)
        and (lines or before["line_items"] == after["line_items"])
        and (questionnaire or before["questionnaire"] == after["questionnaire"])
    )
