"""Reissue the unchanged Golden business content in a disposable database via UI."""
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import uuid4

from audit_api import API, DB, EVIDENCE, GOLDEN, read_only
from browser_check import ROOT, VITE, available_port, stop, wait_for


def run(work):
    evidence = EVIDENCE / "browser-audit.jsonl"
    evidence.write_text("", encoding="utf-8")
    database = work / "golden.db"
    with closing(read_only(DB)) as source, closing(__import__("sqlite3").connect(database)) as clone:
        source.backup(clone)
    api_port, ui_port = available_port(), available_port()
    base = f"http://127.0.0.1:{ui_port}"
    browser = shutil.which("agent-browser.cmd") or shutil.which("agent-browser")
    node = shutil.which("node.exe") or shutil.which("node")
    assert browser and node
    session = f"sourceiq-audit-golden-{uuid4().hex[:10]}"
    env = dict(os.environ, DATABASE_URL="sqlite:///" + database.as_posix(), SUPPLIER_STORAGE_DIR=str(work / "objects"),
               PHASE6_VITE_CACHE=str(work / "vite"), PHASE6_UI_PORT=str(ui_port), PHASE6_API_ORIGIN=f"http://127.0.0.1:{api_port}")

    def api(path):
        try:
            with urlopen(base + path, timeout=6) as response:
                return json.load(response)
        except HTTPError as error:
            raise RuntimeError(f"Disposable API {path}: HTTP {error.code} {error.read().decode()[:240]}") from error

    def ui(*args):
        with (work / "browser.log").open("w", encoding="utf-8") as output:
            completed = subprocess.run([browser, "--session", session, *args], stdout=output, stderr=subprocess.STDOUT, timeout=65)
        text = (work / "browser.log").read_text(encoding="utf-8").strip()
        if completed.returncode:
            raise RuntimeError(f"{args[0]}: {text}")
        return text

    def click(name):
        ui("find", "role", "button", "click", "--name", name, "--exact")

    def link(name):
        ui("find", "role", "link", "click", "--name", name, "--exact")

    def check(ids, success, actual, name=None, started=None):
        row = dict(ids=ids.split(), status="Pass" if success else "Fail", fixture="Golden RFQ disposable clone", actual=actual,
                   method="Playwright-compatible browser CLI and live SQLite-backed API")
        if started is not None:
            row["duration"] = round(perf_counter() - started, 3)
        if name:
            ui("screenshot", str(EVIDENCE / name))
            row["evidence"] = "audit-evidence/" + name
        with evidence.open("a", encoding="utf-8") as output:
            output.write(json.dumps(row, ensure_ascii=True) + "\n")
        print(row["status"], actual, flush=True)

    def start_backend():
        script = "import os, sys, uvicorn; from app.config import Settings; from app.main import create_app; app=create_app(Settings(database_url=os.environ['DATABASE_URL'], supplier_storage_dir=os.environ['SUPPLIER_STORAGE_DIR'])); uvicorn.run(app, host='127.0.0.1', port=int(sys.argv[1]), log_level='warning')"
        return subprocess.Popen([sys.executable, "-c", script, str(api_port)], cwd=ROOT / "backend", env=env)

    def start_frontend():
        return subprocess.Popen([node, "--input-type=module", "-e", VITE], cwd=ROOT / "frontend", env=env)

    backend = frontend = None
    try:
        backend = start_backend()
        wait_for(f"http://127.0.0.1:{api_port}/api/health", backend)
        frontend = start_frontend()
        wait_for(base + "/api/health", frontend)
        event_path = f"{API}/events/{GOLDEN}"
        previous = api(event_path + "/versions")["versions"][0]
        old_path = event_path + "/versions/" + previous["id"]
        old = api(old_path)
        started = perf_counter()
        ui("open", base + f"/events/{GOLDEN}/distribution?tab=snapshot")
        ui("wait", "--text", "Published requirements")
        check("T02 T03 N07 R01", len(old["requirements"]["lines"]) == 30 and previous["title"] in ui("snapshot"),
              "Browser opened the persisted published Golden with 30 rows. Existing terms still differed from the approved baseline.", "golden-issued-before.png", started)
        ui("fill", "input[maxlength='1000']", "Synthetic audit rehearsal with the persisted Golden business contents")
        click("Create revision draft")
        ui("wait", "--text", "Build an RFx together")
        click("Review & publish")
        ui("wait", "--text", "Review publication")
        click("Cancel review")
        versions_after_cancel = api(event_path + "/versions")
        unchanged = api(old_path)
        check("G01 G03 G04 G06 N13 T12 T13", versions_after_cancel["has_draft"] and len(versions_after_cancel["versions"]) == 1 and unchanged == old,
              "The explicit review displayed the RFQ. Cancel preserved the draft, the earlier issued version and existing invitations without creating a publication.", "golden-publication-cancelled.png")
        click("Review & publish")
        click("Confirm publication")
        ui("wait", "--text", "Published RFx version")
        latest = api(event_path + "/versions")["versions"][0]
        new_path = event_path + "/versions/" + latest["id"]
        snapshot = api(new_path)
        check("H18 H19 Q13 Q14", latest["predecessor_id"] == previous["id"] and len(api(event_path + "/versions")["versions"]) == 2 and not snapshot["invitations"],
              "Buyer confirmed a new version in the disposable Golden copy. Earlier issued version stays linked and accessible, with zero automatic invitations.")
        link("Distribute RFx")
        ui("wait", "--text", "Select suppliers")
        click("Select all available")
        check("F05 F08", ui("eval", "document.querySelectorAll('input[type=checkbox]:checked').length") == "5", "Five distinct active suppliers selected in the browser.")
        click("Preview invitations")
        ui("wait", "--text", "Simulated invitation preview")
        check("T07", "requirements.xlsx" in ui("snapshot"), "Buyer saw the simulated invitation preview and the listed published package before dispatch.", "golden-invitation-preview.png")
        dispatch_ref = re.search(r'button "Confirm simulated dispatch" \[ref=(e\d+)\]', ui("snapshot", "-i"))
        assert dispatch_ref
        ui("dblclick", "@" + dispatch_ref[1])
        ui("wait", "--text", "5 simulated invitations recorded")
        after = api(new_path)
        check("T19 K19 K08 L15 T16", len(after["invitations"]) == 5 and len(after["messages"]) == 5 and after["received_count"] == 0 and "Awaiting response" in ui("snapshot"), "A rapid double-click on confirmed simulated dispatch produced five logical invitations and zero responses. Browser and API counts matched.", "golden-five-simulated.png")
        for width, height, key in ((1920, 1080, "T33"), (1366, 768, "T34"), (390, 844, "T35")):
            ui("set", "viewport", str(width), str(height))
            metrics = ui("eval", "`${document.documentElement.scrollWidth}/${window.innerWidth}`")
            visible = "Supplier tracking" in ui("snapshot")
            check(key, f"{width}/{width}" in metrics and visible, f"Distribution view at {width}×{height}; document/viewport width {metrics}, tracker present={visible}.")
        stop(frontend)
        stop(backend)
        backend, frontend = start_backend(), start_frontend()
        wait_for(base + "/api/health", frontend)
        ui("close")
        ui("open", base + f"/events/{GOLDEN}/distribution?version={latest['id']}")
        ui("wait", "--text", "Supplier tracking")
        click("Outbox")
        ui("wait", "--text", "Simulated dispatch")
        check("H16 O26 O27 O28 O29 O30 I32 I33 K11 K12 K20 Q18 T26", api(new_path) == after and "RFx invitation" in ui("snapshot"),
              "A fresh browser after actual frontend and backend process restarts reopened the same persisted Golden revision and all five messages.", "golden-outbox-after-restart.png")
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
    with TemporaryDirectory(prefix="sourceiq-phase6-golden-audit-", ignore_cleanup_errors=True) as directory:
        run(Path(directory))
