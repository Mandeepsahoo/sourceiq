"""Offline QA-only scoring for smoke_phase7_formats artifacts; never imported by the app."""
import argparse
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TRUTH_PATH = ROOT / "backend" / "tests" / "fixtures" / "ground_truth" / "synthetic_ground_truth.json"
SUPPLIERS = {
    "Aster Vale Carton Works": "SYN-01",
    "Morrowline Corrugated": "SYN-02",
    "Northstar Fiber Packaging": "SYN-03",
    "Juniper Fold Cartons": "SYN-04",
    "Cedar Bridge Packaging": "SYN-05",
}


def code_of(line):
    for key in ("supplier_item_code", "buyer_sku"):
        value = line.get(key)
        match = re.search(r"\bCTN-\d{3}\b", value or "", re.I)
        if match:
            return match.group().upper()
    return None


def decimal_value(value):
    if not value:
        return None
    cleaned = str(value).replace(",", "")
    match = re.search(r"(?<![A-Za-z])\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        return Decimal(match.group())
    except InvalidOperation:
        return None


def primary_source(supplier, sources):
    code = SUPPLIERS[supplier]
    candidates = [source for source in sources if source_role(source) in {"supplier_response", "email_body"}]
    if code == "SYN-05":
        return next((source for source in candidates if source.get("format") == "email_body"), None)
    if code == "SYN-04":
        return next((source for source in candidates if source.get("format") in {"jpeg", "png"}), None)
    return next((source for source in candidates if "quotation" in source.get("name", "").casefold()), None)


def questionnaire_source(sources):
    return next((source for source in sources if source_role(source) == "questionnaire"), None)


def source_role(source):
    if source.get("role"):
        return source["role"]
    name = source.get("name", "").casefold()
    if "questionnaire_response" in name:
        return "questionnaire"
    if "certificate_not_valid" in name:
        return "certificate"
    if "capability_statement" in name:
        return "technical_support"
    if source.get("format") == "email_body":
        return "email_body"
    return "supplier_response"


def normalize_text(value):
    return " ".join(re.sub(r"[^\w]+", " ", (value or "").casefold()).split())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    artifact = json.loads(args.artifact.read_text(encoding="utf-8"))
    truth = json.loads(TRUTH_PATH.read_text(encoding="utf-8"))
    totals = {key: 0 for key in ("expected_lines", "extracted_line_candidates", "price_candidates", "correct_price_values",
        "matched_prices", "correct_prices", "matched_currencies", "correct_currencies",
        "matched_units", "correct_units", "checked_evidence", "unavailable_evidence", "invalid_evidence",
        "expected_questionnaire_answers", "identified_questionnaire_answers", "exact_questionnaire_answers",
        "exact_source_code_matches", "source_codes_present")}
    suppliers = []
    for row in artifact:
        supplier = row.get("supplier")
        if supplier not in SUPPLIERS:
            continue
        code = SUPPLIERS[supplier]
        source = primary_source(supplier, row.get("sources", []))
        expected = truth["quote_truth"][code]
        expected_map = {item["line_code"]: item for item in expected}
        extracted = (source or {}).get("lines", [])
        actual_map = {}
        for line in extracted:
            identity = code_of(line)
            if identity:
                actual_map.setdefault(identity, []).append(line)
        expected_codes = set(expected_map)
        actual_codes = set(actual_map)
        matched_codes = expected_codes & actual_codes
        expected_prices = {}
        for item in expected:
            price = Decimal(item["quoted_rate"])
            expected_prices[price] = expected_prices.get(price, 0) + 1
        actual_prices = [decimal_value(line.get("price")) for line in extracted]
        actual_prices = [value for value in actual_prices if value is not None]
        actual_price_counts = {}
        for price in actual_prices:
            actual_price_counts[price] = actual_price_counts.get(price, 0) + 1
        correct_price_values = sum(min(count, actual_price_counts.get(price, 0)) for price, count in expected_prices.items())
        currency_correct = sum((line.get("currency") or "").upper() == (expected[0]["currency"] if expected else "")
                               for line in extracted if line.get("currency"))
        expected_unit = expected[0]["quoted_uom"] if expected else ""
        unit_correct = 0
        for line in extracted:
            unit_text = " ".join(str(line.get(key) or "") for key in ("unit", "basis_quantity", "basis_unit")).casefold()
            unit_correct += int((expected_unit == "per_kg" and "kg" in unit_text) or
                (expected_unit == "per_100_pieces" and ("100" in unit_text and ("piece" in unit_text or "carton" in unit_text))) or
                (expected_unit == "per_finished_carton" and "carton" in unit_text and "100" not in unit_text))
        evidence = (source or {}).get("evidence", [])
        evidence_counts = {state: sum(item["status"] == state for item in evidence)
                           for state in ("checked", "unavailable", "invalid")}
        count_detected = min(len(extracted), len(expected_codes))
        for key, value in (("expected_lines", len(expected_codes)), ("extracted_line_candidates", len(extracted)),
            ("price_candidates", len(actual_prices)), ("correct_price_values", correct_price_values),
            ("matched_prices", len(actual_prices)), ("correct_prices", correct_price_values),
            ("matched_currencies", sum(bool(line.get("currency")) for line in extracted)), ("correct_currencies", currency_correct),
            ("matched_units", len(extracted)), ("correct_units", unit_correct),
            ("exact_source_code_matches", len(matched_codes)), ("source_codes_present", len(actual_codes))):
            totals[key] += value
        for key, value in evidence_counts.items():
            totals[f"{key}_evidence"] += value
        q_source = questionnaire_source(row.get("sources", []))
        q_expected = truth["questionnaire_truth"][code]
        q_actual = {}
        for answer in (q_source or {}).get("questionnaire_answers", []):
            candidate = answer.get("candidate_code")
            if candidate:
                q_actual.setdefault(candidate, []).append(answer.get("answer") or "")
        q_identified = set(q_actual) & set(q_expected)
        q_exact = sum(any(normalize_text(answer) == normalize_text(q_expected[q_code]) for answer in q_actual[q_code])
                      for q_code in q_identified)
        totals["expected_questionnaire_answers"] += len(q_expected)
        totals["identified_questionnaire_answers"] += len(q_identified)
        totals["exact_questionnaire_answers"] += q_exact
        suppliers.append({"supplier": supplier, "source": source.get("name") if source else None,
            "expected_line_count": len(expected_codes), "extracted_line_candidates": len(extracted),
            "exact_source_codes_matched": len(matched_codes), "source_codes_present": len(actual_codes),
            "unmatched_expected_source_codes": sorted(expected_codes - actual_codes) if source else sorted(expected_codes),
            "false_positive_source_codes": sorted(actual_codes - expected_codes),
            "price_value_multiset_exact": f"{correct_price_values}/{len(actual_prices)}",
            "currency_exact": f"{currency_correct}/{sum(bool(line.get('currency')) for line in extracted)}",
            "pricing_unit_exact": f"{unit_correct}/{len(extracted)}", "evidence": evidence_counts,
            "unidentified_line_candidates": len(extracted) - sum(len(values) for values in actual_map.values()),
            "questionnaire_answers": {"expected": len(q_expected), "identified": len(q_identified),
                "exact_text_match": q_exact, "unmapped_or_missing_codes": sorted(set(q_expected) - set(q_actual))}})
    for key in ("line_count_precision", "line_count_recall", "price_accuracy", "currency_accuracy", "pricing_unit_accuracy",
                "questionnaire_code_coverage", "questionnaire_exact_answer_accuracy"):
        numerator, denominator = {
            "line_count_precision": (min(totals["expected_lines"], totals["extracted_line_candidates"]), totals["extracted_line_candidates"]),
            "line_count_recall": (min(totals["expected_lines"], totals["extracted_line_candidates"]), totals["expected_lines"]),
            "price_accuracy": (totals["correct_prices"], totals["matched_prices"]),
            "currency_accuracy": (totals["correct_currencies"], totals["matched_currencies"]),
            "pricing_unit_accuracy": (totals["correct_units"], totals["matched_units"]),
            "questionnaire_code_coverage": (totals["identified_questionnaire_answers"], totals["expected_questionnaire_answers"]),
            "questionnaire_exact_answer_accuracy": (totals["exact_questionnaire_answers"], totals["identified_questionnaire_answers"]),
        }[key]
        totals[key] = round(100 * numerator / denominator, 2) if denominator else None
    report = {"artifact": str(args.artifact), "truth_dataset": truth["dataset_id"],
        "method": "Counts extracted line candidates against independently authored expected row counts. Compares raw price-value multisets, currency, and unit categories; it does not infer or score final SKU mapping. Source-code exact matches are reported separately. No normalization is performed.",
        "totals": totals, "suppliers": suppliers}
    encoded = json.dumps(report, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
