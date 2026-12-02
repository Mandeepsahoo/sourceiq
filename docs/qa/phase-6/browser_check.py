"""Run the Phase 6 buyer journey against temporary loopback services and a fresh seed."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[3]
VITE = """
import { createServer } from 'vite';
const vite = await createServer({
  configLoader: 'runner', cacheDir: process.env.PHASE6_VITE_CACHE,
  server: { host: '127.0.0.1', port: Number(process.env.PHASE6_UI_PORT), strictPort: true,
    proxy: { '/api': { target: process.env.PHASE6_API_ORIGIN, changeOrigin: true } } },
});
await vite.listen();
"""
SERVER = """
import os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import uvicorn
from app import supplier_intake
from app.main import app
late = Path(os.environ['PHASE6_LATE_MARKER'])
supplier_intake.utc_now = lambda: datetime.now(timezone.utc) + (timedelta(days=90) if late.exists() else timedelta())
uvicorn.run(app, host='127.0.0.1', port=int(sys.argv[1]), log_level='warning')
"""


def available_port(preferred=0):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", preferred))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def check(description, result):
    assert result, description
    print(f"PASS {description}", flush=True)


def wait_for(url, process):
    for _ in range(180):
        if process.poll() is not None:
            raise RuntimeError(f"Service exited with status {process.returncode}")
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (URLError, OSError):
            time.sleep(.2)
    raise RuntimeError(f"Service did not start at {url}")


def stop(process):
    if process is not None and process.poll() is None:
        process.terminate()
        process.wait(timeout=12)


def run(work):
    browser = shutil.which("agent-browser.cmd") or shutil.which("agent-browser")
    node = shutil.which("node.exe") or shutil.which("node")
    assert browser and node
    session = f"sourceiq-phase6-{uuid4().hex[:10]}"
    api_port, ui_port = available_port(), available_port(5174)
    base = f"http://127.0.0.1:{ui_port}"
    api = f"http://127.0.0.1:{api_port}"
    late = work / "after-cutoff"
    env = dict(os.environ, DATABASE_URL="sqlite:///" + (work / "qa.db").as_posix(),
               SUPPLIER_STORAGE_DIR=str(work / "objects"), PHASE6_VITE_CACHE=str(work / "vite"),
               PHASE6_LATE_MARKER=str(late), PHASE6_UI_PORT=str(ui_port), PHASE6_API_ORIGIN=api,
               PYTHONDONTWRITEBYTECODE="1")
    with (work / "seed.log").open("w", encoding="utf-8") as output:
        subprocess.run([sys.executable, "-c", "from scripts.generate_demo_data import build_line_items, calculate_historical_rates, seed_reference_data; items=build_line_items(); seed_reference_data(items, calculate_historical_rates(items))"],
                       cwd=ROOT / "backend", env=env, check=True, stdout=output)

    def ui(*args):
        with (work / "browser.log").open("w", encoding="utf-8") as output:
            result = subprocess.run([browser, "--session", session, *args], stdout=output, stderr=subprocess.STDOUT, timeout=85)
        text = (work / "browser.log").read_text(encoding="utf-8").strip()
        if result.returncode:
            raise RuntimeError(f"{args[0]} failed: {text}")
        return text

    def get(path):
        with urlopen(base + "/api" + path, timeout=8) as response:
            return json.load(response)

    def click(name):
        ui("find", "role", "button", "click", "--name", name, "--exact")

    def link(name):
        ui("find", "role", "link", "click", "--name", name, "--exact")

    def publish():
        ui("wait", "--fn", "[...document.querySelectorAll('button')].find(button => button.textContent.includes('Review & publish'))?.disabled === false")
        click("Review & publish")
        ui("wait", "--text", "Review publication")
        click("Confirm publication")
        ui("wait", "--text", "Published RFx version")

    native_download = True

    def verify_download(filename, expected):
        nonlocal native_download
        selector = f"a[aria-label={json.dumps('Download ' + filename)}]"
        file = work / f"{uuid4().hex}-{filename}"
        if native_download:
            try:
                ui("download", selector, str(file))
                return file.read_bytes() == expected
            except RuntimeError as exc:
                if "Download was canceled" not in str(exc):
                    raise
                native_download = False
                print("LIMIT Browser driver canceled the native file save. The same visible link is checked by fetching and hashing its bytes in the browser.", flush=True)
        href = f"document.querySelector({json.dumps(selector)}).href"
        result = ui("eval", f"(async()=>{{const r=await fetch({href});const data=await r.arrayBuffer(); const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join(''); return `${{r.status}}:${{hash}}:${{r.headers.get('Content-Disposition')}}`;}})()")
        return f"200:{sha256(expected).hexdigest()}:attachment;" in result

    def start_api():
        return subprocess.Popen([sys.executable, "-c", SERVER, str(api_port)], cwd=ROOT / "backend", env=env)

    backend = frontend = None
    try:
        backend = start_api()
        wait_for(api + "/api/health", backend)
        frontend = subprocess.Popen([node, "--input-type=module", "-e", VITE], cwd=ROOT / "frontend", env=env)
        wait_for(base + "/api/health", frontend)
        check(f"Vite on port {ui_port} reached the disposable FastAPI database", get("/health")["status"] == "ok")

        ui("open", base + "/responses")
        ui("wait", "--text", "No supplier responses yet")
        click("Open seeded demo RFx")
        ui("wait", "--text", "Build an RFx together")
        event = ui("eval", "location.pathname.split('/')[2]").strip('"')
        ui("wait", "input[type='datetime-local']")
        button_disabled = ui("eval", "[...document.querySelectorAll('button')].find(button => button.textContent.includes('Review & publish')).disabled")
        check("Incomplete draft disabled publication in the browser", button_disabled == "true")
        deadline = (datetime.now(timezone.utc) + timedelta(days=30, hours=5, minutes=30)).strftime("%Y-%m-%dT%H:%M")
        draft = get(f"/rfx/conversations/by-event/{event}")
        # Set up a valid draft through the existing API. The acceptance under test
        # is the browser's explicit review and publication of that saved draft.
        edit = Request(base + f"/api/rfx/conversations/{draft['conversation_id']}/draft", method="PATCH",
                       data=json.dumps({"response_deadline": deadline + ":00+05:30"}).encode(),
                       headers={"Content-Type": "application/json", "If-Match": json.dumps(draft["draft_revision"])})
        with urlopen(edit, timeout=8) as response:
            saved = json.load(response)
        check("Existing draft API persisted an explicit cutoff and cleared readiness blockers", saved["version"]["response_deadline"] and not saved["missing_required_fields"] and not saved["pending_assumptions"])
        ui("reload")
        publish()
        link("Distribute RFx")
        ui("wait", "--text", "Select suppliers")
        version = get(f"/distribution/events/{event}/versions")["versions"][0]["id"]
        version_path = f"/distribution/events/{event}/versions/{version}"
        check("Published snapshot retained 30 SKUs and 15 demo questions", len(get(version_path)["requirements"]["lines"]) == 30 and len(get(version_path)["requirements"]["questionnaire"]) == 15)
        click("Select all available")
        click("Preview invitations")
        ui("wait", "--text", "Simulated invitation preview")
        preview = ui("snapshot")
        check("Five personalized invitations previewed actual package attachments", all(fragment in preview for fragment in ("requirements.xlsx", "supplier-questionnaire.xlsx", "commercial-terms.txt", "Cedar Bridge", "Aster Vale")))
        click("Confirm simulated dispatch")
        ui("wait", "--text", "5 simulated invitations recorded")
        workspace = get(version_path)
        check("Confirmed dispatch recorded five version-bound simulated messages", len(workspace["invitations"]) == 5 and len(workspace["messages"]) == 5 and all(row["version_id"] == version for row in workspace["messages"]))

        click("Simulate all five responses")
        ui("wait", "--text", "5 new responses received")
        workspace = get(version_path)
        originals = [row for row in workspace["messages"] if row["direction"] == "inbound"]
        check("Five original replies reached the browser inbox with exact record-based counts", len(originals) == workspace["received_count"] == 5 and sum(invite["response_count"] for invite in workspace["invitations"]) == 5 and not any(row["late"] for row in originals))
        ui("scroll", "up", "1500")
        click("Invitations")
        click("Simulate all five responses")
        ui("wait", "--text", "5 duplicate messages")
        check("Replay left five submissions and reported duplicates", get(version_path)["received_count"] == 5)
        aster = next(row for row in originals if "Aster Vale" in (row["vendor_name"] or ""))
        link(aster["subject"])
        ui("wait", "--text", "Original documents")
        filename = "SYN-01_aster_vale_quotation.xlsx"
        reference = (ROOT / "backend/fixtures/source_documents" / filename).read_bytes()
        check("The original supplier link returned byte-for-byte identical contents", verify_download(filename, reference))
        check("The response screen shows extraction and qualification as pending", all(text in ui("snapshot") for text in ("Awaiting extraction", "Qualification pending")))

        stop(backend)
        backend = start_api()
        wait_for(api + "/api/health", backend)
        ui("reload")
        ui("wait", "--text", "Original documents")
        check("The same original attachment survived a real backend restart", verify_download(filename, reference))

        ui("scroll", "up", "2000")
        link("RFx responses")
        link("Record response")
        ui("wait", "--text", "Record supplier response")
        unsupported = work / "unsupported.rtf"
        unsupported.write_text("Unaccepted response format", encoding="utf-8")
        ui("fill", "input[name='subject']", "Additional quotation email")
        ui("upload", "input[type='file']", str(unsupported))
        click("Save supplier response")
        ui("wait", "--text", "is unsupported")
        check("Unsupported upload showed a buyer-visible error and saved no response", get(version_path)["received_count"] == 5)
        click("Clear files")
        ui("fill", "textarea[name='body']", "Original emailed quotation text retained.")
        late.touch()
        click("Save supplier response")
        ui("wait", "--text", "Associate unmatched response")
        new_url = ui("eval", "location.pathname").strip('"')
        new_id = new_url.split("/")[-1]
        detail = get(f"/distribution/events/{event}/messages/{new_id}")
        check("Email-only intake kept the body, showed the late state and held unknown supplier association", detail["late"] and not detail["documents"] and detail["body"] == "Original emailed quotation text retained." and detail["vendor_id"] is None)
        ui("select", "select[aria-label='Supplier']", aster["vendor_id"])
        ui("wait", "--text", "Confirm this is a revised quotation")
        ui("select", "select[aria-label='Previous quotation']", aster["submission_id"])
        click("Save association")
        ui("wait", "--text", "Quotation history")
        detail = get(f"/distribution/events/{event}/messages/{new_id}")
        check("Manual association created a separate revision with original reply history", detail["vendor_id"] == aster["vendor_id"] and [item["revision_number"] for item in detail["history"]] == [2, 1])

        ui("scroll", "up", "2000")
        link("RFx responses")
        click("Published RFx")
        ui("fill", "input[maxlength='1000']", "Revised procurement scope for browser QA")
        click("Create revision draft")
        ui("wait", "--text", "Build an RFx together")
        ui("fill", "input[placeholder='Name this sourcing event']", "Revised corrugated packaging demo")
        ui("fill", "input[placeholder='City, site, or delivery hub']", "Nagpur warehouse")
        click("Save scope")
        ui("wait", "--text", "Draft updated.")
        publish()
        link("Distribute RFx")
        ui("wait", "--text", "published requirements differ")
        old = get(version_path)
        check("New published version preserved original scope, and incompatible demo fixtures were blocked", old["requirements"]["delivery_location"].startswith("Buyer distribution hub") and old["requirements"]["status"] == "superseded" and old["received_count"] == 6)
    except Exception:
        try:
            print(ui("snapshot", "-i"), flush=True)
        except Exception:
            pass
        raise
    finally:
        try:
            ui("close")
        finally:
            stop(frontend)
            stop(backend)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="sourceiq-phase6-browser-", ignore_cleanup_errors=True) as directory:
        run(Path(directory))
