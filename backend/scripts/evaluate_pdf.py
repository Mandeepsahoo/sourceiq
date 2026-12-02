"""Opt-in live PDF extraction evaluation on fictional sources in an isolated database."""

import argparse
import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from io import BytesIO
from tempfile import mkdtemp
from time import perf_counter
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.config import REPOSITORY_ROOT, Settings
from app.main import create_app
from app.models import ExtractionSourceRun
from scripts.generate_demo_data import build_line_items, calculate_historical_rates, seed_reference_data


ROOT = REPOSITORY_ROOT
FIXTURE = ROOT / "backend/fixtures/source_documents/SYN-02_morrowline_quotation.pdf"
ORACLE = ROOT / "backend/tests/fixtures/ground_truth/synthetic_ground_truth.json"
API = "/api/distribution"


def expect(response):
    if not response.is_success:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:600]}")
    return response.json()


def prepare(client):
    print("Preparing isolated seeded RFx", flush=True)
    seeded = expect(client.post(API + "/demo/open"))
    print("Seeded RFx opened", flush=True)
    conversation = f"/api/rfx/conversations/{seeded['conversation_id']}"
    expect(client.patch(conversation + "/draft", json={"response_deadline": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()}))
    print("Response deadline saved", flush=True)
    published = expect(client.post(conversation + "/publish", json={"confirm": True}))
    print("RFx published", flush=True)
    release = f"{API}/events/{seeded['event_id']}/versions/{published['version']['id']}"
    vendor = next(item for item in expect(client.get(API + "/vendors")) if item["vendor_code"] == "SYN-02")
    expect(client.post(release + "/invitations/dispatch", json={"vendor_ids": [vendor["id"]], "confirm_simulated_dispatch": True}))
    print("Synthetic invitation dispatched", flush=True)
    received = expect(client.post(release + "/responses/simulate", json={"vendor_id": vendor["id"]}))[0]
    print("Original supplier response received", flush=True)
    return seeded["event_id"], release, vendor["id"], received["message_id"]


def score(state, original, expected_prices):
    preview = state["preview"]
    if not preview or not preview["extraction"]:
        return {"observed_lines": 0, "matched_prices": 0, "expected_lines": len(expected_prices)}
    extraction = preview["extraction"]
    prices = {line["supplier_item_code"]["raw_value"]: line["quoted_price"]["raw_value"]
              for line in extraction["lines"] if line.get("supplier_item_code") and line.get("quoted_price") and
              line["supplier_item_code"]["raw_value"] and line["quoted_price"]["raw_value"]}
    checked = [item for item in preview["evidence"] if item["validation_status"] == "checked"]
    return {"observed_lines": len(extraction["lines"]), "expected_lines": len(expected_prices),
            "matched_prices": sum(any(value in prices.get(code, "") for value in values) for code, values in expected_prices.items()),
            "checked_evidence": len(checked), "total_evidence": len(preview["evidence"]),
            "issues": preview["issues"], "discounts": extraction["discounts"], "pages": preview.get("pdf_pages", [])}


def run(client, engine, modes):
    event, release, vendor, original_message = prepare(client)
    original_bytes = FIXTURE.read_bytes()
    results = []
    predecessor = expect(client.get(f"{API}/events/{event}/messages/{original_message}"))["submission_id"]
    for mode in modes:
        if mode == "original":
            message_id, content = original_message, original_bytes
        else:
            content = changed_pdf(original_bytes, mode)
            posted = expect(client.post(release + "/responses", data={"subject": f"PDF evaluation {mode}",
                "request_id": str(uuid4()), "vendor_id": vendor, "predecessor_id": predecessor},
                files={"files": (f"{mode}.pdf", content, "application/pdf")}))
            message_id = posted["message_id"]
        message = expect(client.get(f"{API}/events/{event}/messages/{message_id}"))
        predecessor = message["submission_id"]
        doc = next(item for item in message["documents"] if item["original_filename"].endswith(".pdf") and
                   (mode != "original" or "quotation" in item["original_filename"]))
        assert sha256(content).hexdigest() == doc["sha256"]
        url = f"{API}/events/{event}/responses/{message['submission_id']}/extraction"
        started = perf_counter()
        print(f"Starting {mode} live extraction", flush=True)
        expect(client.post(url, json={"source_id": doc["id"]}))
        elapsed = round(perf_counter() - started, 2)
        state = next(item for item in expect(client.get(url))["sources"] if item["id"] == doc["id"])
        # Read the independent truth only after the provider result has been committed.
        truth = expected_truth(original_bytes, mode)
        outcome = score(state, content, truth)
        with Session(engine) as session:
            detail = session.get(ExtractionSourceRun, UUID(state["history"][0]["id"]))
            attempts = json.loads(detail.raw_attempts_json)
        meta = [{key: value for key, value in attempt.items() if key not in {"raw_output", "refusals"}} for attempt in attempts]
        result = {"mode": mode, "status": state["status"], "source_hash": doc["sha256"],
                  "run_id": state["history"][0]["id"], "elapsed_seconds": elapsed, "attempts": meta, **outcome}
        results.append(result)
        print(f"{mode}: {result['observed_lines']}/{result['expected_lines']} lines, {result['matched_prices']} exact prices, "
              f"{result['checked_evidence']}/{result['total_evidence']} checked evidence, {elapsed}s", flush=True)
    return results


def expected_truth(original, mode):
    import pymupdf
    if mode == "original":
        # Independent oracle is accessed by evaluation only, after extraction.
        rows = json.loads(ORACLE.read_text(encoding="utf-8"))["quote_truth"]["SYN-02"]
        with pymupdf.open(stream=original, filetype="pdf") as document:
            codes = __import__("re").findall(r"\bML-\d{4}\b", document[0].get_text())
        if len(codes) != len(rows):
            raise RuntimeError("The independent oracle cannot be aligned to the unchanged source rows.")
        return {code: {str(row["quoted_rate"])} for code, row in zip(codes, rows, strict=True)}
    if mode == "changed_price":
        truth = expected_truth(original, "original")
        truth["ML-0410"] = {"91.73"}
        return truth
    if mode in {"independent", "scanned_mixed"}:
        return {"TR-81": {"7.25"}, "TR-82": {"8.45"}}
    return {}


def changed_pdf(original, mode):
    import pymupdf
    if mode in {"independent", "scanned_mixed"}:
        from reportlab.pdfgen import canvas
        buffer = BytesIO()
        book = canvas.Canvas(buffer, pagesize=(595, 842))
        book.drawString(60, 780, "INDEPENDENT FICTIONAL QUOTATION - NORTHERN TRAY CO")
        book.drawString(60, 748, "Quote NT/42; currency USD; rate per finished tray")
        cells = [("Supplier item", "Product specification", "Unit rate", "Minimum order"),
                 ("TR-81", "Reusable polymer tray, blue", "7.25", "50"),
                 ("TR-82", "Recycled polymer insert, grey", "8.45", "75")]
        for row, values in enumerate(cells):
            y = 700 - row * 25
            for x, value in zip((60, 175, 410, 495), values, strict=True):
                book.drawString(x, y, value)
        book.showPage()
        book.drawString(60, 780, "Quotation conditions")
        book.drawString(60, 750, "Payment: Net 30 days. Freight extra. Tax excluded.")
        book.drawString(60, 720, "Footnote: 3% rebate only if both products are awarded and 1000 trays committed.")
        book.save()
        generated = buffer.getvalue()
        if mode == "independent":
            return generated
        with pymupdf.open(stream=generated, filetype="pdf") as document:
            raster = document[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
            mixed = pymupdf.open()
            mixed.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), stream=raster)
            mixed.insert_pdf(document, from_page=1, to_page=1)
            return mixed.tobytes()
    if mode != "changed_price":
        raise ValueError(mode)
    with pymupdf.open(stream=original, filetype="pdf") as document:
        page = document[0]
        rect = page.search_for("52.73")
        if len(rect) != 1:
            raise RuntimeError("Expected source price was not unique; cannot form the controlled revision.")
        page.add_redact_annot(rect[0], fill=(1, 1, 1))
        page.apply_redactions()
        page.insert_text((rect[0].x0, rect[0].y1 - 2), "91.73", fontsize=7.5)
        return document.tobytes(garbage=4, deflate=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modes", nargs="+", default=["original", "changed_price"])
    args = parser.parse_args()
    work = Path(mkdtemp(prefix="phase7c-eval-", dir=ROOT / "backend/data"))
    settings = Settings(database_url=f"sqlite:///{(work / 'evaluation.db').as_posix()}", supplier_storage_dir=work / "objects")
    if not settings.openai_api_key or not (settings.extraction_openai_model or settings.openai_model):
        raise SystemExit("BLOCKED: configure the backend OpenAI API key and extraction model.")
    items = build_line_items()
    seed_reference_data(items, calculate_historical_rates(items), database_url=settings.database_url)
    print("Reference data seeded", flush=True)
    app = create_app(settings)
    print("Isolated API constructed", flush=True)
    with TestClient(app) as client:
        result = run(client, app.state.engine, args.modes)
    output = work / "evaluation.json"
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"Evaluation JSON: {output}\nIsolated database: {work / 'evaluation.db'}", flush=True)


if __name__ == "__main__":
    main()
