"""Opt-in live smoke test. Only the two fabricated text quotations below reach OpenAI."""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import UUID, uuid4

import httpx
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.config import REPOSITORY_ROOT, Settings
from app.main import create_app
from app.models import ExtractionSourceRun, Vendor


def require(response):
    if not response.is_success:
        raise RuntimeError(f"SourceIQ returned {response.status_code}: {response.text}")
    return response.json()


def prepare(client, engine):
    with Session(engine) as session:
        vendor = Vendor(vendor_code="QA7A-TEXT", legal_name="Fictional smoke supplier", display_name="Fictional smoke supplier",
                        fictional=True, annual_capacity_cartons=1000)
        vendor_id = str(vendor.id)
        session.add(vendor)
        session.commit()
    created = require(client.post("/api/rfx/conversations"))
    route = f"/api/rfx/conversations/{created['conversation_id']}"
    require(client.patch(route + "/draft", json={
        "title": "Synthetic text extraction smoke test", "objective": "Verify extraction of one demonstration packaging line.",
        "delivery_location": "Fictional warehouse", "base_currency": "INR", "commercial_terms": "Net 30.",
        "response_deadline": (datetime.now(timezone.utc) + timedelta(days=15)).isoformat(),
        "line_items": [{"line_code": "TEST-CARTON-1", "description": "Plain corrugated carton", "requested_quantity": "25",
                        "requested_uom": "carton", "specifications": "Plain corrugated carton, three ply."}],
    }))
    issued = require(client.post(route + "/publish", json={"confirm": True}))
    return issued["event"]["id"], issued["version"]["id"], vendor_id


def record(client, event, version, vendor, rate, previous):
    content = (f"Synthetic quotation Q-SMOKE.\nBuyer SKU TEST-CARTON-1: Plain corrugated carton.\n"
               f"Quoted unit price: INR {rate} per carton.\nPayment terms: Net 30.\n").encode()
    data = {"subject": "Synthetic text quotation", "request_id": str(uuid4()), "vendor_id": vendor}
    if previous:
        data["predecessor_id"] = previous
    reply = require(client.post(f"/api/distribution/events/{event}/versions/{version}/responses", data=data,
                                files={"files": ("synthetic-quotation.txt", content, "text/plain")}))
    message_path = f"/api/distribution/events/{event}/messages/{reply['message_id']}"
    message = require(client.get(message_path))
    document = message["documents"][0]
    original = client.get(f"{message_path}/documents/{document['id']}")
    assert original.status_code == 200 and original.content == content
    assert document["sha256"] == sha256(content).hexdigest()
    return message, document


def verify(client, engine, event, version, vendor, start):
    old = None
    for rate in ("37.80", "48.65"):
        message, doc = record(client, event, version, vendor, rate, old[0] if old else None)
        submission = message["submission_id"]
        route = f"/api/distribution/events/{event}/responses/{submission}/extraction"
        finish_ui = start(message, doc, route)
        deadline = monotonic() + 115
        while True:
            workspace = require(client.get(route))
            source = workspace["sources"][0]
            if source["status"] not in {"received", "queued", "processing"}:
                break
            if monotonic() > deadline:
                raise RuntimeError("The live extraction job did not reach a terminal status.")
            sleep(0.75)
        if source["status"] == "failed":
            raise RuntimeError(f"Live extraction {source['history'][0]['failure_category']}: {source['history'][0]['diagnostic']}")
        preview = source["preview"]
        matches = [link for link in preview["evidence"] if link["field_path"].endswith(".quoted_price")]
        assert any(rate in (link["original_value"] or "") and link["validation_status"] == "checked"
                   and link["location"]["text_line"] == 3 and rate in link["source_excerpt"] for link in matches), matches
        assert workspace["supplier_id"] == vendor and workspace["version_id"] == version
        with Session(engine) as session:
            stored = session.get(ExtractionSourceRun, UUID(preview["run_id"]))
            attempts = json.loads(stored.raw_attempts_json)
            attempt = attempts[-1]
            assert attempt["response_id"].startswith("resp_") and attempt["usage"]["output_tokens"] > 0
            assert stored.source_sha256 == doc["sha256"] and stored.extraction_json and stored.parsed_json
            print(f"PASS revision {workspace['revision']}: {rate}, evidence line 3, persisted run {stored.run_id}, "
                  f"provider {attempt['model']}, {attempt['usage']['output_tokens']} output tokens, {attempt['latency_ms']} ms", flush=True)
        if finish_ui:
            finish_ui(rate)
        if old:
            assert require(client.get(old[1])) == old[2]
            assert workspace["revision"] == 2 and old[2]["sources"][0]["sha256"] != source["sha256"]
            print("PASS original revision, result, and source hash remained unchanged", flush=True)
        old = (submission, route, workspace)


def loopback_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def in_browser(work: Path, settings: Settings, app):
    browser = shutil.which("agent-browser.cmd") or shutil.which("agent-browser")
    node = shutil.which("node.exe") or shutil.which("node")
    if not browser or not node:
        raise RuntimeError("Install Node and agent-browser to run the browser smoke test.")
    with TestClient(app) as setup_client:
        event, version, vendor = prepare(setup_client, app.state.engine)
    api_port, ui_port = loopback_port(), loopback_port()
    api, ui = f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{ui_port}"
    env = dict(os.environ, DATABASE_URL=settings.database_url, SUPPLIER_STORAGE_DIR=str(settings.supplier_storage_dir),
               EXTRACTION_SMOKE_UI_PORT=str(ui_port), EXTRACTION_SMOKE_API=api, EXTRACTION_SMOKE_VITE_CACHE=str(work / "vite"))
    vite = """
import {createServer} from 'vite';
const server = await createServer({
  configLoader: 'runner', cacheDir: process.env.EXTRACTION_SMOKE_VITE_CACHE,
  server: { host: '127.0.0.1', port: Number(process.env.EXTRACTION_SMOKE_UI_PORT), strictPort: true,
            proxy: { '/api': { target: process.env.EXTRACTION_SMOKE_API, changeOrigin: true } } }
});
await server.listen();
"""
    browser_call = [browser, "--session", f"phase7a-smoke-{uuid4().hex[:8]}"]

    def browse(*args):
        log = work / "agent-browser.log"
        with log.open("w", encoding="utf-8") as output:
            result = subprocess.run([*browser_call, *args], stdout=output, stderr=subprocess.STDOUT, timeout=40)
        visible = log.read_text(encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"Browser {args[0]} failed: {visible.strip()}")
        return visible

    def start(message, document, route):
        browse("open", f"{ui}/events/{event}/distribution/messages/{message['id']}")
        browse("wait", "--text", "Process document")
        browse("find", "role", "button", "click", "--name", "Process document", "--exact")

        def finish(rate):
            browse("wait", "--text", "Evidence checked")
            visible = browse("snapshot")
            assert all(marker in visible for marker in (rate, "Line 3", "Buyer verification pending", document["original_filename"]))
            browse("reload")
            browse("wait", "--text", "Evidence checked")
            assert rate in browse("snapshot")
            print(f"PASS browser showed {rate}, checked evidence and pending buyer verification after refresh", flush=True)

        return finish

    services = []
    with (work / "browser-services.log").open("w", encoding="utf-8") as output:
        try:
            services.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
                            cwd=REPOSITORY_ROOT / "backend", env=env, stdout=output, stderr=subprocess.STDOUT))
            services.append(subprocess.Popen([node, "--input-type=module", "-e", vite], cwd=REPOSITORY_ROOT / "frontend",
                            env=env, stdout=output, stderr=subprocess.STDOUT))
            with httpx.Client(base_url=ui, timeout=10.0) as client:
                for _ in range(70):
                    if any(service.poll() is not None for service in services):
                        raise RuntimeError("A disposable app service exited before the browser smoke test.")
                    try:
                        if client.get("/api/health").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    sleep(0.25)
                else:
                    raise RuntimeError("Disposable browser services could not be reached.")
                verify(client, app.state.engine, event, version, vendor, start)
        finally:
            try:
                browse("close")
            finally:
                for service in reversed(services):
                    if service.poll() is None:
                        service.terminate()
                        service.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true", help="Process both source files from the buyer interface on disposable local ports.")
    args = parser.parse_args()
    work_parent = REPOSITORY_ROOT / "backend/data"
    work_parent.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="phase7a-smoke-", dir=work_parent, ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        settings = Settings(database_url=f"sqlite:///{(work / 'smoke.db').as_posix()}", supplier_storage_dir=work / "objects")
        if not settings.openai_api_key or not (settings.extraction_openai_model or settings.openai_model):
            raise SystemExit("BLOCKED: configure a server-side OpenAI key and model to run this smoke test.")
        app = create_app(settings)
        if args.browser:
            in_browser(work, settings, app)
        else:
            with TestClient(app) as client:
                event, version, vendor = prepare(client, app.state.engine)

                def start(message, doc, route):
                    require(client.post(route, json={"source_id": doc["id"]}))

                verify(client, app.state.engine, event, version, vendor, start)


if __name__ == "__main__":
    main()
