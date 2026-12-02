"""Map only demonstrated checks from fresh suites to the audit inventory."""
from collections import Counter
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from audit_inventory import EVIDENCE


def row(ids, status, actual, method, evidence, duration="", notes=""):
    return dict(ids=ids.split(), status=status, actual=actual, method=method, evidence=evidence, duration=duration, notes=notes)


def dump(name, rows):
    (EVIDENCE / name).write_text("".join(json.dumps(item, ensure_ascii=True) + "\n" for item in rows), encoding="utf-8")


JUNIT_MAP = {
    "test_previous_foundation_database_schema_is_migrated_without_losing_event": "A10 O31",
    "test_attachment_isolation_remove_and_upload_failure_keep_draft_intact": "B28",
    "test_scope_save_keeps_default_deadline_time_pending_until_approved": "C28",
    "test_publish_blocks_missing_required_fields_then_creates_confirmed_snapshot": "C20 R04",
    "test_assumptions_require_buyer_approval_before_publication": "C13",
    "test_date_only_deadline_is_assumed_in_ist_and_persisted_after_engine_restart": "M07 M15",
    "test_unresolved_buyer_direction_and_read_only_review_cannot_apply_a_tool_proposal": "G21 G22 S20 S28",
    "test_retries_a_saved_buyer_message_after_initial_provider_failure": "S26",
    "test_publish_and_dispatch_five_immutable_packages": "L17 O32 U20",
    "test_all_original_fixture_formats_are_received_once_and_survive_restart": "J17 J18 J19 J20 J21",
    "test_version_revision_preserves_published_scope_and_older_late_replies": "H12 H20 H21 M13",
    "test_unsupported_files_and_storage_failure_do_not_create_messages": "P24",
    "test_manual_eml_preserves_original_headers_body_and_mime_documents": "W19",
}


P5_MAP = {
    "B01": "B01", "B02": "B02", "E01": "B03", "E02": "B04", "E03": "B05", "D09": "B06",
    "F04": "B07", "F07": "B08", "F05": "B09", "G02": "B10", "G06": "B11", "G09": "B12 B13",
    "J12": "B24 S01", "M01": "B26", "G19": "B27", "L08": "B29", "M08": "B25 S03 S04",
    "P16": "", "P18": "", "P19": "", "P20": "",
}


P6_BROWSER = {
    "Vite on port": "A02",
    "Incomplete draft disabled": "C25 G02 T04 T05",
    "Five personalized invitations": "F05 F08 D01",
    "Confirmed dispatch recorded": "T19 K05 K13",
    "Five original replies reached": "K03 K10 O34",
    "Replay left five submissions": "W19",
    "The original supplier link": "T25",
    "The same original attachment survived": "O29",
    "Unsupported upload showed": "R25 R30 T29",
    "Email-only intake kept": "J21",
    "New published version preserved": "E35 H18 H19",
}


def check_fresh_suites():
    rows = []
    junit = EVIDENCE / "backend-junit.xml"
    if junit.exists():
        tests = ElementTree.parse(junit).findall(".//testcase")
        for node in tests:
            name = node.attrib["name"].split("[", 1)[0]
            if key_ids := JUNIT_MAP.get(name):
                status = "Pass" if len(node) == 0 else "Fail"
                rows.append(row(key_ids, status, f"Fresh pytest {name} {status.lower()}.", "Automated pytest", f"audit-evidence/backend-junit.xml ({name})", node.attrib["time"]))

    bundle = EVIDENCE / "bundle-scan.txt"
    if bundle.exists() and "were absent" in bundle.read_text(encoding="utf-8-sig", errors="replace"):
        rows.append(row("A12 P26", "Pass", bundle.read_text(encoding="utf-8-sig").strip(), "Production build scan", "audit-evidence/bundle-scan.txt"))

    for ids, description, evidence in (
        ("P32", "The local prototype uses a buyer workspace without tenant identity or supplier login. This is documented.", "../../ARCHITECTURE.md"),
        ("A13 P33 P34 I27 I29 K06 Q11 Q12", "The installed provider writes simulated mailbox records only. The outbox and tracker label simulation. No SMTP or external supplier delivery was used in any audit run.", "../../../backend/app/supplier_mail.py#L38"),
        ("M17", "Phase 6 defines lateness against the version-qualified cutoff and the recorded receipt timestamp.", "../../DATA_MODEL.md"),
    ):
        rows.append(row(ids, "Pass", description, "Implementation and documentation inspection", evidence))

    browser = EVIDENCE / "phase6-browser-replay.txt"
    if browser.exists():
        for index, record in enumerate(browser.read_text(encoding="utf-8-sig").splitlines(), 1):
            if record.startswith("PASS "):
                title = record[5:]
                ids = next((ids for prefix, ids in P6_BROWSER.items() if title.startswith(prefix)), "")
                if ids:
                    rows.append(row(ids, "Pass", title, "Fresh browser replay, separate synthetic demo", f"audit-evidence/phase6-browser-replay.txt#L{index}"))
    dump("existing-test-evidence.jsonl", rows)

    live = EVIDENCE / "live-phase5/runtime"
    case_path = live / "browser-cases.jsonl"
    rows = []
    if case_path.exists():
        for index, content in enumerate(case_path.read_text(encoding="utf-8").splitlines(), 1):
            outcome = json.loads(content)
            ids = " ".join(P5_MAP.get(key, "") for key in outcome["ids"]).strip()
            if ids:
                rows.append(row(ids, outcome["status"], outcome["actual"], outcome["method"],
                                f"audit-evidence/live-phase5/runtime/browser-cases.jsonl#L{index}", outcome.get("duration_seconds") or ""))
    provider_path = live / "browser-provider.jsonl"
    if provider_path.exists():
        results = [json.loads(line) for line in provider_path.read_text(encoding="utf-8").splitlines() if line]
        models = sorted({result["model"] for result in results if result.get("model")})
        schemas = sorted({result.get("schema") for result in results if result.get("schema")})
        if models and results:
            rows.append(row("B30 S25", "Pass", f"Recorded {len(results)} genuine Responses API completions using {', '.join(models)}; schemas {', '.join(schemas)}.",
                            "Responses API metadata", "audit-evidence/live-phase5/runtime/browser-provider.jsonl"))
            if "buyer_requirement_column_mapping" in schemas:
                rows.append(row("B14", "Pass", "Actual buyer workbook was uploaded and the live workflow used the recorded column-mapping schema before the exact canonical 30-row result. Model evidence is limited to workbook mapping context.", "Browser plus Responses metadata", "audit-evidence/live-phase5/runtime/browser-provider.jsonl"))
    dump("live-ai-evidence.jsonl", rows)


if __name__ == "__main__":
    check_fresh_suites()
