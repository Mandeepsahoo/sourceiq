"""Derive Phase 6 traceability and execution reports from the supplied A–W checklist."""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path


QA = Path(__file__).resolve().parent
EVIDENCE = QA / "audit-evidence"


COMPONENTS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVW", (
    "Development services / SQLite startup", "Buyer RFx co-pilot / importer", "Buyer readiness / publication API",
    "Invitation preview / issued snapshot", "Published RFx XLSX and TXT package", "Vendor master / selection UI",
    "Buyer confirmation / publish route", "RFxVersion / revisions", "Simulated outbox / invitations",
    "Supplier artifacts / raw intake", "Invitation tracker", "Dispatch transaction / retry", "UTC deadline / rendering",
    "SourcingEvent / RFxVersion lifecycle", "SQLite / original storage / migration", "API input and confidentiality boundaries",
    "AuditEvent / invitation receipts", "Phase 6 API contract", "Responses API / published conversation",
    "React buyer interface", "Local load and timings", "Version-scoped reads and writes", "Submission / Phase 7 handoff",
), strict=True))

OUTSIDE = {
    **dict.fromkeys("P07 P08 P09 P10 P14 P15 P29 J26 J27".split(), "Supplier login, tenant authorization and public access links are outside the agreed local MVP. Association boundaries are audited separately."),
    "G05": "Supplier selection follows publication. No supplier count applies to that confirmation.",
    "H22": "Amendment is implemented. The conditional fallback for an implementation without amendments does not apply.",
    "E31": "Distribution supplies XLSX and TXT files. Paginated PDF output is outside the agreed scope.",
    "A14": "Simulation has a single built-in provider and no mandatory distribution configuration.",
    "K04": "Queued status depends on a background sender, outside the synchronous simulator.",
    "N14": "Event cancellation is outside the approved lifecycle.",
    "Q04": "The local buyer workspace has no authenticated user identity. Audit entries identify the workspace actor.",
    "Q05": "Unactioned checkbox selections are transient. Confirmed selections are captured by dispatch records.",
}

CRITICAL = set("""A01 A03 A05 A09 A10 A12 A13 A15 B01 B02 B06 B10 B12 B13 B14 B15 B16 B17 B18 B19 B25 B26 B28 B29 B30 C01 C04 C07 C09 C11 C12 C16 C17 C26 C28 D04 D05 D07 D10 D11 D12 D13 D16 D17 D18 D19 D20 D25 D28 E03 E08 E09 E10 E11 E13 E15 E16 E17 E18 E19 E20 E21 E25 E26 E27 E34 E35 F02 F08 F12 F13 F17 G06 G07 G11 G14 G15 G16 G19 G21 G23 G24 G26 G27 G28 H01 H02 H08 H09 H10 H11 H12 H14 H16 H18 I02 I03 I05 I06 I07 I08 I11 I12 I14 I18 I19 I20 I21 I22 I23 I24 I25 I26 I27 I29 I33 J05 J06 J07 J08 J13 J16 J17 J18 J19 J20 J21 J22 J25 K07 K08 K14 K18 K19 L01 L06 L07 L08 L09 L11 L14 L15 L17 L21 L22 L27 L28 L30 M04 M05 M08 M09 M11 N04 N09 N10 N11 N19 O06 O07 P01 P02 P03 P04 P05 P06 P17 P22 P25 P26 P27 P30 P33 P35 Q01 Q07 Q08 Q10 Q16 R04 R06 R11 R15 R26 R29 S02 S05 S06 S07 T07 V01 V02 V03 V04 V05 W01 W02 W03""".split())


def write_csv(path, rows, fields=None):
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def inventory(source):
    suites = {}
    cases = []
    for line in source.read_text(encoding="utf-8-sig").splitlines():
        suite = re.fullmatch(r"## Test Suite ([A-W]) — (.*)", line.strip())
        if suite:
            suites[suite[1]] = suite[2]
        case = re.fullmatch(r"([A-W]\d\d)\. (.*)", line.strip())
        if case and case[1][0] in suites:
            key = case[1]
            classification = "Existing Phase 5 regression requirement" if key[0] == "B" else "Mandatory Phase 6 requirement"
            if key in OUTSIDE:
                classification = "Out-of-scope enhancement"
            elif key[0] == "W":
                classification = "Mandatory Phase 6 requirement"  # Evidence handoff is in scope.
                if re.search(r"(?i)readiness for|future.*(?:implement|perform)", case[2]):
                    classification = "Future-phase functionality"
            elif re.search(r"\b(?:if supported|if implemented|where supported)\b", case[2], re.I):
                classification = "Optional implemented functionality"
            cases.append(dict(id=key, suite=suites[key[0]], requirement=case[2], priority="P0" if key in CRITICAL else "P1",
                              component=COMPONENTS[key[0]], classification=classification))
    assert len(suites) == 23 and len({case["id"] for case in cases}) == len(cases)
    (EVIDENCE / "case-inventory.json").write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    return cases


def render(cases):
    trace, execution = [], []
    outcomes = {}
    for file in ("existing-test-evidence.jsonl", "browser-audit.jsonl", "live-ai-evidence.jsonl", "independent-api.jsonl", "boundary-evidence.jsonl", "live-quantity-evidence.jsonl"):
        path = EVIDENCE / file
        if path.exists():
            for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                result = json.loads(line)
                result.setdefault("evidence", f"audit-evidence/{file}#L{index}")
                for key in result["ids"]:
                    outcomes[key] = result
    for case in cases:
        key = case["id"]
        result = outcomes.get(key, {})
        if key in OUTSIDE and not result:
            result = {"status": "Not Applicable", "actual": OUTSIDE[key], "evidence": "PHASE_6_TEST_PLAN.md#scope-and-architecture"}
        status = result.get("status", "Not Executed")
        notes = result.get("notes", "")
        trace.append({"Requirement ID": "P6-" + key, "Requirement": case["requirement"],
                      "Reference": "Aerchain F01 / Phase 5 checkpoint" if key[0] == "B" else "Aerchain F02 / Phase 6 QA brief " + key[0],
                      "Implementation component": case["component"], "Test cases": key, "Coverage": status, "Scope classification": case["classification"]})
        execution.append({"Test Case ID": key, "Suite": case["suite"], "Requirement": case["requirement"], "Priority": case["priority"],
                          "Preconditions": result.get("preconditions", "Applicable local buyer workflow or scoped disposable test"),
                          "Test data": result.get("fixture", ""), "Method": result.get("method", ""), "Expected": case["requirement"],
                          "Actual": result.get("actual", "No case-specific verification recorded."), "Status": status,
                          "Duration (seconds)": result.get("duration", ""), "Evidence": result.get("evidence", ""), "Defect ID": result.get("defect", ""), "Notes": notes})
    write_csv(QA / "PHASE_6_REQUIREMENT_TRACEABILITY_MATRIX.csv", trace)
    write_csv(QA / "PHASE_6_TEST_CASES.csv", execution)
    summary = {letter: dict(Counter(case["Status"] for case in execution if case["Test Case ID"].startswith(letter))) for letter in COMPONENTS}
    statistics = {"total": len(execution), "outcomes": dict(Counter(case["Status"] for case in execution)), "suites": summary,
                  "p0": dict(Counter(case["Status"] for case in execution if case["Priority"] == "P0"))}
    (EVIDENCE / "coverage.json").write_text(json.dumps(statistics, indent=2), encoding="utf-8")
    update_uat(statistics, cases)
    return statistics


def update_uat(statistics, cases):
    report = QA / "PHASE_6_UAT_REPORT.md"
    if not report.is_file():
        return
    impacts = dict(zip(COMPONENTS, (
        "Read-only and isolated startup verified; some launcher cases open", "Live core workflow passed; historical source blocked",
        "Readiness defects in semantic scope, deadline clear and duplicate SKU", "Approved Golden terms and confidentiality fail",
        "30 canonical rows preserved; original and budget gates fail", "Synthetic supplier selection verified; contact-policy gaps untested",
        "Buyer approval, cancel and rollback verified", "Issued version and amendments preserved",
        "Five simulated recipients; confidentiality failed", "Preferred formats verified; approved terms failed",
        "Partial failure status unavailable", "Whole batch rolled back; safe manual workaround demonstrated",
        "UTC conversion and boundary verified; Golden cutoff differs", "Publish transitions safe; partial failure display absent",
        "Relationships and scoped persistence observed", "Internal buyer information disclosed in supplier artifacts",
        "Publication/dispatch logged; failed attempts missing", "Version linkage works; partial outcome gap",
        "Live draft AI works; published summary blocked", "Browser core confirmed; native save capture limited",
        "Local subset within measured targets", "Observed event/version isolation within buyer workspace", "Handoff linked; quantity and geography gates remain",
    ), strict=True))
    totals = Counter(statistics["outcomes"])
    applicable = statistics["total"] - totals["Not Applicable"]
    executed = totals["Pass"] + totals["Fail"]
    p0 = Counter(statistics["p0"])
    p0_total = sum(p0.values()) - p0["Not Applicable"]
    p0_executed = p0["Pass"] + p0["Fail"]
    names = {case["id"][0]: case["suite"] for case in cases}
    lines = ["<!-- coverage:start -->", "",
             f"{statistics['total']} scenarios identified; {applicable} applicable. {executed} executed, {totals['Pass']} passed, {totals['Fail']} failed, {totals['Blocked']} blocked, {totals['Not Applicable']} not applicable and {totals['Not Executed']} not executed. Execution coverage **{executed / applicable:.1%}**. Pass rate among executed **{totals['Pass'] / executed:.1%}**.", "",
             f"Applicable P0 cases **{p0_total}**. Executed **{p0_executed} ({p0_executed / p0_total:.1%})**; **{p0['Pass']} passed**, **{p0['Fail']} failed**, **{p0['Blocked']} blocked**, and **{p0['Not Executed']} not executed**. The P0 acceptance target was 100% executed and passed.", "",
             "| Suite | Total | Executed | Pass | Fail | Blocked | N/A | Not run | Release impact |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for letter, suite in statistics["suites"].items():
        counts = Counter(suite)
        lines.append(f"| {letter} — {names[letter]} | {sum(counts.values())} | {counts['Pass'] + counts['Fail']} | {counts['Pass']} | {counts['Fail']} | {counts['Blocked']} | {counts['Not Applicable']} | {counts['Not Executed']} | {impacts[letter]} |")
    lines += ["", "<!-- coverage:end -->"]
    original = report.read_text(encoding="utf-8")
    report.write_text(re.sub(r"<!-- coverage:start -->.*?<!-- coverage:end -->", lambda _: "\n".join(lines), original, flags=re.S), encoding="utf-8")


if __name__ == "__main__":
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    cases = inventory(Path(sys.argv[1])) if len(sys.argv) > 1 else json.loads((EVIDENCE / "case-inventory.json").read_text(encoding="utf-8"))
    result = render(cases)
    print(f"{result['total']} scenarios across {len(result['suites'])} suites. {result['outcomes']}")
