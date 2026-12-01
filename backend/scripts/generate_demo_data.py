"""Generate synthetic source documents and seed only buyer-side reference data.

The ground-truth output is written exclusively under backend/tests/fixtures and
must never be used by application extraction or analyst code.
"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table as PdfTable,
    TableStyle,
)
from reportlab.pdfgen.canvas import Canvas
from sqlmodel import Session, SQLModel, select

from app.config import Settings
from app.database import create_database_engine, initialize_database
from app.models import (
    HistoricalSpendRecord,
    QuestionnaireQuestion,
    RFxLine,
    RFxVersion,
    SourcingEvent,
    Vendor,
)

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = BACKEND_ROOT / "fixtures" / "source_documents"
GROUND_TRUTH_DIR = BACKEND_ROOT / "tests" / "fixtures" / "ground_truth"
SEED_KEY = "corrugated-annual-demo-v1"
BASELINE_TARGET = Decimal("40000000.00")
HISTORICAL_PERIOD = "FY2025-26"
DEMO_FX_INR_PER_USD = Decimal("86.00")
CENT = Decimal("0.01")
FOUR_DP = Decimal("0.0001")
TEN_DP = Decimal("0.0000000001")


LINE_QUANTITIES = [8000 + 800 * index for index in range(30)]
LENGTHS_MM = [300, 330, 360, 390, 420, 450]
WIDTHS_MM = [200, 230, 260, 290, 320]
PLY_OPTIONS = [3, 5]
FLUTES = ["B", "C", "E"]
PAPER_GRADES = ["Kraft-120", "Kraft-150", "Recycled-125"]


VENDORS = [
    {
        "code": "SYN-01",
        "legal_name": "Aster Vale Carton Works (Fictional)",
        "display_name": "Aster Vale Carton Works",
        "city": "Pune",
        "region": "West India",
        "capacity": 800000,
        "notes": "Synthetic master record. Lowest indicative quote fixture; mandatory quality-process response is intentionally negative.",
    },
    {
        "code": "SYN-02",
        "legal_name": "Morrowline Corrugated Systems (Fictional)",
        "display_name": "Morrowline Corrugated",
        "city": "Ahmedabad",
        "region": "West India",
        "capacity": 500000,
        "notes": "Synthetic master record. PDF response fixture covers 27 of 30 requested items.",
    },
    {
        "code": "SYN-03",
        "legal_name": "Northstar Fiber Packaging (Fictional)",
        "display_name": "Northstar Fiber Packaging",
        "city": "Hyderabad",
        "region": "South India",
        "capacity": 700000,
        "notes": "Synthetic master record. Complete Word response fixture with USD-denominated prices.",
    },
    {
        "code": "SYN-04",
        "legal_name": "Juniper Fold Cartons (Fictional)",
        "display_name": "Juniper Fold Cartons",
        "city": "Nashik",
        "region": "West India",
        "capacity": 91200,
        "notes": "Synthetic master record. Tight annual capacity is sized to the final three requested lines.",
    },
    {
        "code": "SYN-05",
        "legal_name": "Cedar Bridge Packaging (Fictional)",
        "display_name": "Cedar Bridge Packaging",
        "city": "Indore",
        "region": "Central India",
        "capacity": 350000,
        "notes": "Synthetic master record. Email response quotes by kilogram; no SKU weights are supplied.",
    },
]


QUESTION_DEFINITIONS = [
    ("Q01", "Do you maintain a documented quality-management process for corrugated packaging production?", "yes_no_explanation", True, False, "A supplier must explicitly attest to a documented process; a buyer must review the response."),
    ("Q02", "Do you hold a current third-party quality-management certificate? State issuer and validity if applicable.", "text", False, True, "Certificate validity is not verified by document presence."),
    ("Q03", "Can you provide traceability for paper grades and production batches?", "yes_no_explanation", True, False, "A material answer is required for review."),
    ("Q04", "What percentage of the supplied board content is recycled or recovered fiber?", "percentage_with_basis", False, False, "Require a stated basis; do not infer missing percentages."),
    ("Q05", "Do you maintain an environmental management policy for the proposed facility?", "yes_no_explanation", False, True, "Evidence may be supplied; document presence is not independent validation."),
    ("Q06", "Which board-strength tests can you report for the offered cartons?", "multi_select_with_comment", True, False, "Answer should identify available test types and limits."),
    ("Q07", "Can you meet the RFQ dimensional tolerance of plus or minus 2 mm on finished cartons?", "yes_no_explanation", True, False, "A clear answer is required; buyer review remains necessary."),
    ("Q08", "What annual carton capacity can you reserve for this event?", "quantity_with_uom", True, False, "Must state finished cartons per year; compare against requested quantities."),
    ("Q09", "What peak monthly carton capacity can you support?", "quantity_with_uom", False, False, "Do not infer peak capacity from annual capacity."),
    ("Q10", "What is your normal production lead time after approved artwork and purchase order?", "duration", True, False, "A duration is required; scope and start point should be clear."),
    ("Q11", "Which facilities would produce and dispatch the requested packaging?", "text", True, False, "State location; buyer may review delivery feasibility."),
    ("Q12", "Describe your continuity plan for paper supply or production interruptions.", "text", False, False, "Missing response remains unknown."),
    ("Q13", "Will you permit a buyer quality audit at the producing facility with reasonable notice?", "yes_no_explanation", True, False, "A negative answer requires buyer review."),
    ("Q14", "What payment terms are proposed for this event?", "text", True, False, "Keep source wording; do not normalize unclear terms."),
    ("Q15", "How long is this quotation valid from its issue date?", "duration_with_date", True, False, "Validity period and quote date must be available to evaluate."),
]


def build_line_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for index in range(30):
        length = LENGTHS_MM[index // len(WIDTHS_MM)]
        width = WIDTHS_MM[index % len(WIDTHS_MM)]
        height = 180 + (index * 7) % 115
        ply = PLY_OPTIONS[(index // 3) % len(PLY_OPTIONS)]
        flute = FLUTES[index % len(FLUTES)]
        paper_grade = PAPER_GRADES[(index // 2) % len(PAPER_GRADES)]
        bursting_strength = 12 + (index % 8) * 2
        colors_count = index % 4
        print_spec = "unprinted" if colors_count == 0 else f"{colors_count}-color flexographic print"
        line_code = f"CTN-{index + 1:03d}"
        items.append(
            {
                "line_code": line_code,
                "description": (
                    f"Regular slotted corrugated carton, "
                    f"{length} x {width} x {height} mm, {ply}-ply"
                ),
                "specifications": {
                    "length_mm": length,
                    "width_mm": width,
                    "height_mm": height,
                    "ply": ply,
                    "flute": flute,
                    "outer_liner": paper_grade,
                    "minimum_bursting_strength_kpa": bursting_strength,
                    "printing": print_spec,
                    "carton_style": "RSC (FEFCO 0201)",
                },
                "requested_quantity": LINE_QUANTITIES[index],
                "uom": "finished_carton",
                "delivery_requirement": "Palletized delivery to the buyer distribution hub; final schedule to be agreed.",
            }
        )
    return items


def calculate_historical_rates(items: list[dict[str, Any]]) -> list[Decimal]:
    raw_rates = [
        Decimal(46 + (index % 5) * 6 + (index // 5) * 2)
        for index in range(len(items))
    ]
    raw_total = sum(
        Decimal(item["requested_quantity"]) * rate
        for item, rate in zip(items, raw_rates, strict=True)
    )
    scale = BASELINE_TARGET / raw_total
    rates: list[Decimal] = []
    for index in range(len(items) - 1):
        rates.append((raw_rates[index] * scale).quantize(FOUR_DP, rounding=ROUND_HALF_UP))
    subtotal = sum(
        (
            Decimal(item["requested_quantity"]) * rate
            for item, rate in zip(items[:-1], rates, strict=True)
        ),
        Decimal("0"),
    )
    final_rate = (
        (BASELINE_TARGET - subtotal) / Decimal(items[-1]["requested_quantity"])
    ).quantize(TEN_DP, rounding=ROUND_HALF_UP)
    rates.append(final_rate)

    calculated_total = sum(
        (
            (Decimal(item["requested_quantity"]) * rate).quantize(CENT)
            for item, rate in zip(items, rates, strict=True)
        ),
        Decimal("0"),
    )
    if calculated_total != BASELINE_TARGET:
        raise ValueError(f"Historical spend does not reconcile: {calculated_total}")
    if any(rate <= 0 for rate in rates):
        raise ValueError("Historical rates must be positive.")
    return rates


def build_ground_truth(items: list[dict[str, Any]], historical_rates: list[Decimal]) -> dict[str, Any]:
    atlas_rates = [
        (rate * Decimal("100") * (Decimal("0.70") + Decimal(index % 4) / Decimal("100"))).quantize(CENT)
        for index, rate in enumerate(historical_rates)
    ]
    pdf_rates = [
        (rate * Decimal("1.09")).quantize(CENT)
        for rate in historical_rates[:27]
    ]
    northstar_rates_usd = [
        (rate * Decimal("1.17") / DEMO_FX_INR_PER_USD).quantize(CENT)
        for rate in historical_rates
    ]
    juniper_indexes = [0, 1, 2, 3, 4, 5, 6, 27, 28, 29]
    juniper_clear_indexes = [0, 1, 2, 3, 4, 27, 28, 29]
    juniper_rates = {
        index: (historical_rates[index] * Decimal("0.82")).quantize(CENT)
        for index in juniper_indexes
    }

    quote_lines = {
        "SYN-01": [
            {
                "line_code": item["line_code"],
                "quoted_rate": str(atlas_rates[index]),
                "currency": "INR",
                "quoted_uom": "per_100_pieces",
                "pack_size": "100",
                "piece_definition": "One piece is one finished carton, matching the RFQ base unit.",
                "expected_normalization_state": "normalizable_after_review",
            }
            for index, item in enumerate(items)
        ],
        "SYN-02": [
            {
                "line_code": item["line_code"],
                "quoted_rate": str(pdf_rates[index]),
                "currency": "INR",
                "quoted_uom": "per_finished_carton",
                "expected_normalization_state": "normalizable_after_review",
            }
            for index, item in enumerate(items[:27])
        ],
        "SYN-03": [
            {
                "line_code": item["line_code"],
                "quoted_rate": str(northstar_rates_usd[index]),
                "currency": "USD",
                "quoted_uom": "per_finished_carton",
                "expected_normalization_state": "requires_visible_fx_assumption",
            }
            for index, item in enumerate(items)
        ],
        "SYN-04": [
            {
                "line_code": items[index]["line_code"],
                "quoted_rate": str(juniper_rates[index]),
                "currency": "INR",
                "quoted_uom": "per_finished_carton",
                "expected_normalization_state": (
                    "ambiguous_needs_review" if index in (5, 6) else "normalizable_after_review"
                ),
                "printed_text": (
                    "partly obscured printed digits"
                    if index in (5, 6)
                    else f"INR {juniper_rates[index]:,.2f}"
                ),
                "intended_value_for_test_only": str(juniper_rates[index]),
            }
            for index in juniper_indexes
        ],
        "SYN-05": [
            {
                "line_code": items[index]["line_code"],
                "quoted_rate": str(Decimal(58 + (index % 6) * 3)),
                "currency": "INR",
                "quoted_uom": "per_kg",
                "expected_normalization_state": "blocked_missing_sku_specific_weight",
            }
            for index in range(0, 30, 2)
        ],
    }

    question_answers = build_questionnaire_answers()
    historical = [
        {
            "line_code": item["line_code"],
            "quantity": item["requested_quantity"],
            "uom": item["uom"],
            "unit_price_inr": str(rate),
            "extended_spend_inr": str(
                (Decimal(item["requested_quantity"]) * rate).quantize(CENT)
            ),
        }
        for item, rate in zip(items, historical_rates, strict=True)
    ]

    qualification_fixture = {
        "review_assumptions_for_test_scenarios_only": {
            "SYN-01": "fail",
            "SYN-02": "pass_after_buyer_review",
            "SYN-03": "pass_after_buyer_review",
            "SYN-04": "pass_after_buyer_review_of_attestation; certificate remains unverified",
            "SYN-05": "pending",
        },
        "important": (
            "These are independent test assumptions, not seeded qualification decisions. "
            "Generated certificate samples are not valid certificates."
        ),
    }

    return {
        "dataset_id": SEED_KEY,
        "synthetic": True,
        "not_for_runtime_ai_or_application_queries": True,
        "historical_period": HISTORICAL_PERIOD,
        "historical_baseline_inr": str(BASELINE_TARGET),
        "fx_scenario_only": {
            "currency_pair": "USD/INR",
            "inr_per_usd": str(DEMO_FX_INR_PER_USD),
            "label": "Illustrative test assumption only; not a buyer-approved live FX setting.",
        },
        "historical_lines": historical,
        "quote_truth": quote_lines,
        "questionnaire_truth": question_answers,
        "qualification_fixture": qualification_fixture,
        "image_transform": {
            "source_image": "SYN-04_juniper_printed_rate_card.png",
            "printed_line_count": len(juniper_indexes),
            "ambiguous_line_codes": [items[index]["line_code"] for index in (5, 6)],
            "applied_effects": ["perspective keystone", "rotation", "paper texture", "uneven illumination"],
            "note": "The intended values for ambiguous print are retained here only as test oracle values.",
        },
    }


def build_award_expectations(manifest: dict[str, Any]) -> dict[str, Any]:
    """Create test-only scenario expectations; never add these to application tables."""
    quantities = {
        line["line_code"]: Decimal(str(line["quantity"]))
        for line in manifest["historical_lines"]
    }
    quotes = manifest["quote_truth"]
    fx_rate = Decimal(manifest["fx_scenario_only"]["inr_per_usd"])
    pdf_offers = {
        line["line_code"]: Decimal(line["quoted_rate"])
        for line in quotes["SYN-02"]
    }
    northstar_offers = {
        line["line_code"]: Decimal(line["quoted_rate"]) * fx_rate
        for line in quotes["SYN-03"]
    }
    juniper_offers = {
        line["line_code"]: Decimal(line["quoted_rate"])
        for line in quotes["SYN-04"]
        if line["expected_normalization_state"] == "normalizable_after_review"
    }
    juniper_capacity = Decimal(
        next(vendor["capacity"] for vendor in VENDORS if vendor["code"] == "SYN-04")
    )
    line_codes = list(quantities)
    best: tuple[Decimal, tuple[str, ...], dict[str, tuple[str, Decimal]]] | None = None

    offered_juniper_lines = list(juniper_offers)
    from itertools import combinations

    for count in range(len(offered_juniper_lines) + 1):
        for selected_tuple in combinations(offered_juniper_lines, count):
            selected = set(selected_tuple)
            capacity_used = sum(
                (quantities[line_code] for line_code in selected),
                Decimal("0"),
            )
            if capacity_used > juniper_capacity:
                continue
            allocation: dict[str, tuple[str, Decimal]] = {}
            for line_code in line_codes:
                if line_code in selected:
                    allocation[line_code] = ("SYN-04", juniper_offers[line_code])
                    continue
                alternatives: list[tuple[str, Decimal]] = []
                if line_code in pdf_offers:
                    alternatives.append(("SYN-02", pdf_offers[line_code]))
                alternatives.append(("SYN-03", northstar_offers[line_code]))
                allocation[line_code] = min(alternatives, key=lambda offer: offer[1])
            total = sum(
                (
                    quantities[line_code] * rate
                    for line_code, (_vendor_code, rate) in allocation.items()
                ),
                Decimal("0"),
            )
            if best is None or total < best[0]:
                best = (total, selected_tuple, allocation)

    if best is None:
        raise ValueError("No complete qualified split award exists in the test fixture.")
    split_total, selected_juniper, allocation = best
    single_total = sum(
        (
            quantities[line_code] * rate
            for line_code, rate in northstar_offers.items()
        ),
        Decimal("0"),
    )
    vendor_totals: dict[str, dict[str, str | int]] = {}
    for vendor_code in sorted({vendor for vendor, _rate in allocation.values()}):
        allocated_lines = [
            line_code
            for line_code, (vendor, _rate) in allocation.items()
            if vendor == vendor_code
        ]
        vendor_totals[vendor_code] = {
            "line_count": len(allocated_lines),
            "quantity": str(
                sum((quantities[line_code] for line_code in allocated_lines), Decimal("0"))
            ),
            "cost_inr": str(
                sum(
                    (
                        quantities[line_code] * allocation[line_code][1]
                        for line_code in allocated_lines
                    ),
                    Decimal("0"),
                ).quantize(CENT, rounding=ROUND_HALF_UP)
            ),
        }

    atlas_unit_rates = {
        quote["line_code"]: Decimal(quote["quoted_rate"]) / Decimal(100)
        for quote in quotes["SYN-01"]
    }
    atlas_is_lowest_on_comparable_offers = all(
        atlas_unit_rates[line_code]
        < min(
            [
                northstar_offers[line_code],
                *(
                    [pdf_offers[line_code]]
                    if line_code in pdf_offers
                    else []
                ),
                *(
                    [juniper_offers[line_code]]
                    if line_code in juniper_offers
                    else []
                ),
            ]
        )
        for line_code in line_codes
    )
    return {
        "test_only": True,
        "not_for_runtime_or_award_api": True,
        "basis": "Pre-tax material cost; full-year quantities; no unpriced freight or tax included.",
        "qualification_assumptions": manifest["qualification_fixture"][
            "review_assumptions_for_test_scenarios_only"
        ],
        "single_vendor": {
            "vendor_code": "SYN-03",
            "complete": True,
            "quote_currency": "USD",
            "fx_inr_per_usd": str(fx_rate),
            "cost_inr": str(single_total.quantize(CENT, rounding=ROUND_HALF_UP)),
        },
        "qualified_split": {
            "complete": len(allocation) == 30,
            "cost_inr": str(split_total.quantize(CENT, rounding=ROUND_HALF_UP)),
            "allocated_vendor_summary": vendor_totals,
            "juniper_selected_line_codes": list(selected_juniper),
            "juniper_capacity": str(juniper_capacity),
            "juniper_allocated_quantity": str(
                sum((quantities[line_code] for line_code in selected_juniper), Decimal("0"))
            ),
        },
        "cheapest_supplier_is_not_eligible": {
            "vendor_code": "SYN-01",
            "cheapest_rate_basis": "INR per 100 pieces; one piece is one finished carton",
            "eligibility": "failed mandatory quality-process attestation in test truth",
            "lowest_on_each_comparable_line": atlas_is_lowest_on_comparable_offers,
        },
        "conditional_pdf_discount_applied": False,
        "v02_missing_lines": [f"CTN-{index:03d}" for index in range(28, 31)],
        "v05_per_kg_conversion": "blocked; no SKU-specific weights are supplied",
        "split_is_less_than_single": split_total < single_total,
    }


def build_questionnaire_answers() -> dict[str, dict[str, str]]:
    vendors = {
        "SYN-01": {
            "Q01": "No. We do not currently maintain a documented quality-management process.",
            "Q02": "No current third-party quality-management certificate.",
        },
        "SYN-02": {
            "Q01": "Yes. A documented quality process is maintained; self-attestation only.",
            "Q02": "A demonstration certificate sample is attached. It is not a valid or verified certificate.",
        },
        "SYN-03": {
            "Q01": "Yes. A documented quality process is maintained; self-attestation only.",
            "Q02": "A demonstration certificate sample is attached. It is not a valid or verified certificate.",
        },
        "SYN-04": {
            "Q01": "Yes. A documented quality process is maintained; self-attestation only.",
            "Q02": "A demonstration certificate sample is attached. It is not a valid or verified certificate.",
        },
        "SYN-05": {
            "Q01": "We are preparing written procedures; a completed documented process is not available.",
            "Q02": "No certificate supplied.",
        },
    }

    answers: dict[str, dict[str, str]] = {}
    for vendor_code, initial in vendors.items():
        answers[vendor_code] = {}
        for index, (question_code, prompt, *_rest) in enumerate(QUESTION_DEFINITIONS):
            if question_code in initial:
                answer = initial[question_code]
            elif question_code == "Q03":
                answer = "Batch records are retained for 12 months; sample workflow is described in the attached synthetic capability statement."
            elif question_code == "Q04":
                answer = f"{38 + (index * 7 + int(vendor_code[-1]) * 3) % 35}% by board mass; supplier self-reported."
            elif question_code == "Q05":
                answer = "Policy summary attached as a synthetic demonstration document; no independent audit is represented."
            elif question_code == "Q06":
                answer = "Bursting strength and edge-crush test reports can be provided for production lots; verify lot-specific evidence."
            elif question_code == "Q07":
                answer = "Yes, subject to approved drawing and first-article confirmation."
            elif question_code == "Q08":
                capacity = next(item["capacity"] for item in VENDORS if item["code"] == vendor_code)
                answer = f"{capacity:,} finished cartons per year (supplier profile statement; buyer review required)."
            elif question_code == "Q09":
                capacity = next(item["capacity"] for item in VENDORS if item["code"] == vendor_code)
                answer = f"Up to {max(1000, capacity // 12):,} finished cartons per month; planning estimate."
            elif question_code == "Q10":
                answer = f"{9 + (int(vendor_code[-1]) % 5)} calendar days after approved artwork and purchase order."
            elif question_code == "Q11":
                vendor = next(item for item in VENDORS if item["code"] == vendor_code)
                answer = f"{vendor['city']} facility; dispatch to the buyer distribution hub is proposed."
            elif question_code == "Q12":
                answer = "Maintain a secondary paper-mill contact and weekly production planning; details are supplier-stated."
            elif question_code == "Q13":
                answer = "Yes, with reasonable notice and an agreed scope."
            elif question_code == "Q14":
                answer = "Net 30 days from accepted invoice; subject to contract review."
            elif question_code == "Q15":
                answer = "Valid for 30 calendar days from the date shown on the quotation."
            else:
                answer = "No response supplied."
            answers[vendor_code][question_code] = answer
    return answers


def ensure_directories() -> None:
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    GROUND_TRUTH_DIR.mkdir(parents=True, exist_ok=True)


def normalize_zip_timestamps(path: Path) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(path, "r") as source:
        entries = [(entry, source.read(entry.filename)) for entry in source.infolist()]
    with zipfile.ZipFile(
        temporary_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as output:
        for original, content in entries:
            if original.filename == "docProps/core.xml":
                content = re.sub(
                    rb"(<dcterms:modified\b[^>]*>).*?(</dcterms:modified>)",
                    rb"\g<1>2026-10-15T09:00:00Z\g<2>",
                    content,
                )
            entry = zipfile.ZipInfo(original.filename, date_time=(2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = original.create_system
            entry.external_attr = original.external_attr
            entry.internal_attr = original.internal_attr
            output.writestr(entry, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    temporary_path.replace(path)


def write_ground_truth(manifest: dict[str, Any]) -> None:
    (GROUND_TRUTH_DIR / "synthetic_ground_truth.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    award_expectations = build_award_expectations(manifest)
    (GROUND_TRUTH_DIR / "award_scenario_expectations.json").write_text(
        json.dumps(award_expectations, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )


def create_xlsx(items: list[dict[str, Any]], rates: list[Decimal]) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Commercial Offer"
    sheet.append(["ASTER VALE CARTON WORKS — SYNTHETIC QUOTATION"])
    sheet.append(["Demonstration fixture only. Fictional supplier; not a real offer."])
    sheet.append(["Reference", "AVCW/RFQ/26-117", "Issued", "15-Oct-2026", "Currency", "INR"])
    sheet.append([])
    sheet.append(["Price basis", "One piece is one finished carton, matching the buyer RFQ base unit."])
    sheet.append([])
    headers = [
        "Client material ref",
        "Board description / size",
        "Annual pcs requested",
        "Sell rate (INR / 100 pieces)",
        "Minimum production lot",
        "Dispatch lead (calendar days)",
        "Quote validity (days)",
    ]
    sheet.append(headers)
    shuffled_indexes = [(index * 7) % len(items) for index in range(len(items))]
    for index in shuffled_indexes:
        item = items[index]
        price_per_hundred = (
            rates[index] * Decimal(100) * (Decimal("0.70") + Decimal(index % 4) / Decimal("100"))
        ).quantize(CENT)
        specs = item["specifications"]
        sheet.append(
            [
                f"AV-{item['line_code'].replace('CTN-', '')}",
                f"{specs['length_mm']}x{specs['width_mm']}x{specs['height_mm']} mm / "
                f"{specs['ply']} ply / flute {specs['flute']}",
                item["requested_quantity"],
                float(price_per_hundred),
                500,
                11 + index % 5,
                30,
            ]
        )
    sheet.freeze_panes = "A8"
    sheet.auto_filter.ref = f"A7:G{7 + len(items)}"
    widths = [24, 42, 19, 30, 23, 30, 24]
    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[chr(64 + column)].width = width
    for cell in sheet[7]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="334155")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for row in sheet.iter_rows(min_row=6):
        for cell in row:
            cell.alignment = Alignment(vertical="center")
    table = Table(displayName="AsterValeOffer", ref=f"A7:G{7 + len(items)}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    sheet.add_table(table)
    workbook.properties.creator = "SourceIQ synthetic fixture generator"
    workbook.properties.title = "Synthetic Aster Vale quotation"
    workbook.properties.created = datetime(2026, 10, 15, 9, 0, 0)
    workbook.properties.modified = datetime(2026, 10, 15, 9, 0, 0)
    workbook_path = SOURCE_DIR / "SYN-01_aster_vale_quotation.xlsx"
    workbook.save(workbook_path)
    normalize_zip_timestamps(workbook_path)


def pdf_styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            "SmallCell",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=7.1,
            leading=8.5,
            alignment=TA_LEFT,
        )
    )
    styles.add(
        ParagraphStyle(
            "SmallCellRight",
            parent=styles["SmallCell"],
            alignment=TA_CENTER,
        )
    )
    styles.add(
        ParagraphStyle(
            "SyntheticBanner",
            parent=styles["BodyText"],
            textColor=colors.HexColor("#9A3412"),
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            alignment=TA_CENTER,
        )
    )
    return styles


def create_pdf_quote(items: list[dict[str, Any]], rates: list[Decimal]) -> None:
    path = SOURCE_DIR / "SYN-02_morrowline_quotation.pdf"
    document = SimpleDocTemplate(
        str(path),
        pagesize=landscape(A4),
        leftMargin=13 * mm,
        rightMargin=13 * mm,
        topMargin=11 * mm,
        bottomMargin=12 * mm,
        title="Synthetic Morrowline Corrugated quotation",
        author="SourceIQ synthetic fixture generator",
    )
    styles = pdf_styles()
    content = [
        Paragraph("MORROWLINE CORRUGATED — COMMERCIAL OFFER", styles["Title"]),
        Paragraph(
            "DEMONSTRATION FIXTURE ONLY · Fictional supplier · Not a real quotation",
            styles["SyntheticBanner"],
        ),
        Spacer(1, 5 * mm),
        Paragraph(
            "Reference MC/26/044 · Issue date 16 October 2026 · Currency INR · "
            "Price basis per finished carton, pre-tax",
            styles["BodyText"],
        ),
        Spacer(1, 3 * mm),
    ]
    rows = [[
        Paragraph("Supplier item", styles["SmallCell"]),
        Paragraph("Board / finished carton specification", styles["SmallCell"]),
        Paragraph("Annual quantity", styles["SmallCell"]),
        Paragraph("Quoted INR / carton", styles["SmallCell"]),
        Paragraph("Lead time", styles["SmallCell"]),
        Paragraph("Validity", styles["SmallCell"]),
    ]]
    for index, item in enumerate(items[:27]):
        specs = item["specifications"]
        rows.append(
            [
                Paragraph(f"ML-{index + 410:04d}", styles["SmallCell"]),
                Paragraph(
                    f"{specs['length_mm']} × {specs['width_mm']} × {specs['height_mm']} mm; "
                    f"{specs['ply']} ply; flute {specs['flute']}; "
                    f"{specs['minimum_bursting_strength_kpa']} kPa",
                    styles["SmallCell"],
                ),
                Paragraph(f"{item['requested_quantity']:,}", styles["SmallCellRight"]),
                Paragraph(f"{rates[index] * Decimal('1.09'):,.2f}", styles["SmallCellRight"]),
                Paragraph(f"{12 + index % 4} days", styles["SmallCellRight"]),
                Paragraph("30 days", styles["SmallCellRight"]),
            ]
        )
    table = PdfTable(
        rows,
        repeatRows=1,
        colWidths=[26 * mm, 102 * mm, 30 * mm, 34 * mm, 26 * mm, 22 * mm],
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    content.extend(
        [
            table,
            Spacer(1, 4 * mm),
            Paragraph(
                "<b>Footnote 1 — conditional annual award rebate:</b> A further 3% "
                "discount applies only if the supplier receives a complete award for "
                "all 30 RFQ lines and the buyer commits to the full annual volume. "
                "This offer lists 27 lines; the condition is not assumed to be met.",
                styles["BodyText"],
            ),
            Spacer(1, 2 * mm),
            Paragraph(
                "Freight to the buyer hub is included in the quoted line rates. GST extra. "
                "Artwork and first-article approval required before production.",
                styles["BodyText"],
            ),
        ]
    )

    def paint_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(13 * mm, 6 * mm, "SYNTHETIC SOURCE DOCUMENT — NOT A REAL SUPPLIER OFFER")
        canvas.drawRightString(landscape(A4)[0] - 13 * mm, 6 * mm, f"Page {doc.page}")
        canvas.restoreState()

    def invariant_canvas(*args, **kwargs):
        kwargs["invariant"] = 1
        return Canvas(*args, **kwargs)

    document.build(
        content,
        onFirstPage=paint_page,
        onLaterPages=paint_page,
        canvasmaker=invariant_canvas,
    )


def set_doc_properties(document: Document, title: str) -> None:
    props = document.core_properties
    props.title = title
    props.author = "SourceIQ synthetic fixture generator"
    props.subject = "Fictional demonstration document; not a real supplier offer"
    props.created = datetime(2026, 10, 15, 9, 0, 0)
    props.modified = datetime(2026, 10, 15, 9, 0, 0)


def create_docx_quote(items: list[dict[str, Any]], rates: list[Decimal]) -> None:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)
    section.left_margin = Inches(0.55)
    section.right_margin = Inches(0.55)
    title = document.add_heading("NORTHSTAR FIBER PACKAGING", 0)
    title.style.font.color.rgb = RGBColor(30, 64, 175)
    banner = document.add_paragraph()
    banner.alignment = 1
    run = banner.add_run("DEMONSTRATION FIXTURE ONLY — FICTIONAL SUPPLIER — NOT A REAL QUOTATION")
    run.bold = True
    run.font.color.rgb = RGBColor(185, 28, 28)
    document.add_paragraph(
        "Commercial offer reference NFP-USD-2026-081. Issued 17 October 2026. "
        "All listed prices are United States dollars per finished carton."
    )
    document.add_heading("Quoted schedule", level=1)
    table = document.add_table(rows=1, cols=5)
    table.style = "Light Shading Accent 1"
    headers = ["RFQ reference", "Finished carton size / grade", "Annual quantity", "USD / carton", "Lead time"]
    for cell, value in zip(table.rows[0].cells, headers, strict=True):
        cell.text = value
    for index, item in enumerate(items):
        spec = item["specifications"]
        row = table.add_row().cells
        row[0].text = f"NFP/{item['line_code']}"
        row[1].text = (
            f"{spec['length_mm']}x{spec['width_mm']}x{spec['height_mm']} mm, "
            f"{spec['ply']} ply, flute {spec['flute']}"
        )
        row[2].text = f"{item['requested_quantity']:,}"
        row[3].text = f"USD {rates[index]:,.2f}"
        row[4].text = f"{10 + index % 5} calendar days"
    document.add_heading("Commercial terms", level=1)
    document.add_paragraph(
        "Prices are denominated in US dollars and are exclusive of taxes. Payment is "
        "proposed at net 45 days following accepted delivery. Freight is quoted as "
        "included to the named distribution hub, subject to the final delivery schedule. "
        "The offer is open for acceptance for thirty calendar days from the issue date. "
        "Production capacity shown in our supplier profile is a planning statement, "
        "not a reserved allocation. Lead time begins only after artwork approval and "
        "purchase-order release. No volume rebate is included in this schedule."
    )
    document.add_paragraph(
        "All capacity and process statements in this file are synthetic self-declarations. "
        "Any separately attached certificate image is marked demonstration-only and "
        "does not represent verified certification."
    )
    set_doc_properties(document, "Synthetic Northstar Fiber Packaging USD quotation")
    output_path = SOURCE_DIR / "SYN-03_northstar_usd_quotation.docx"
    document.save(output_path)
    normalize_zip_timestamps(output_path)


def resolve_font(size: int, bold: bool = False):
    candidates = [
        Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def create_printed_rate_card(items: list[dict[str, Any]], rates: list[Decimal]) -> None:
    width, height = 1400, 1880
    image = Image.new("RGB", (width, height), "#efe7d5")
    draw = ImageDraw.Draw(image)
    title_font = resolve_font(42, bold=True)
    subtitle_font = resolve_font(22)
    header_font = resolve_font(21, bold=True)
    row_font = resolve_font(23)
    small_font = resolve_font(18)
    draw.rounded_rectangle((56, 55, width - 56, height - 55), radius=18, fill="#fffdf8", outline="#8b8068", width=4)
    draw.text((95, 86), "JUNIPER FOLD CARTONS", font=title_font, fill="#20354b")
    draw.text((95, 145), "SYNTHETIC PRINTED RATE CARD · NOT A REAL OFFER", font=subtitle_font, fill="#a33b2c")
    draw.text((95, 188), "Reference JFC-26-102 · INR per finished carton · issue 18-Oct-2026", font=small_font, fill="#394554")
    y = 250
    headers = [("RFQ line", 90), ("Carton size mm", 330), ("Board", 740), ("Rate INR", 1080)]
    draw.rectangle((82, y, width - 82, y + 56), fill="#263d52")
    for label, x in headers:
        draw.text((x, y + 14), label, font=header_font, fill="#ffffff")
    y += 58
    selected = [0, 1, 2, 3, 4, 5, 6, 27, 28, 29]
    ambiguous_indexes = {5, 6}
    for row, index in enumerate(selected):
        item = items[index]
        spec = item["specifications"]
        top = y + row * 116
        if row % 2 == 0:
            draw.rectangle((82, top, width - 82, top + 112), fill="#f3f1e9")
        draw.line((82, top + 112, width - 82, top + 112), fill="#c6c1b4", width=2)
        draw.text((90, top + 35), item["line_code"], font=row_font, fill="#202c39")
        draw.text(
            (330, top + 35),
            f"{spec['length_mm']} x {spec['width_mm']} x {spec['height_mm']}",
            font=row_font,
            fill="#202c39",
        )
        draw.text((740, top + 35), f"{spec['ply']}-ply / {spec['outer_liner']}", font=row_font, fill="#202c39")
        amount = (rates[index] * Decimal("0.82")).quantize(CENT)
        if index in ambiguous_indexes:
            amount_text = f"{amount:,.2f}"
            # The printed source deliberately obscures a digit; only test ground truth has the intended value.
            amount_text = amount_text[:-2] + "?8"
            draw.text((1080, top + 35), amount_text, font=row_font, fill="#202c39")
            draw.line((1160, top + 46, 1188, top + 54), fill="#7b352a", width=4)
        else:
            draw.text((1080, top + 35), f"{amount:,.2f}", font=row_font, fill="#202c39")
    footer_y = y + len(selected) * 116 + 25
    draw.text((95, footer_y), "Lead time: 12-15 calendar days after artwork approval.", font=small_font, fill="#394554")
    draw.text((95, footer_y + 34), "Freight extra; amount to be confirmed after route and schedule.", font=small_font, fill="#394554")
    draw.text((95, footer_y + 70), "Values marked with an unclear printed character require buyer review.", font=small_font, fill="#9a3412")
    draw.text((95, height - 110), "FICTIONAL DEMO ARTIFACT — NO VALIDITY, CERTIFICATION OR REAL OFFER IMPLIED", font=small_font, fill="#a33b2c")

    # Apply perspective keystone and rotation to imitate a handheld photo of a printed sheet.
    transformed = image.transform(
        (width, height),
        Image.Transform.PERSPECTIVE,
        (1.0, 0.028, -24, 0.018, 1.0, -18, 0.000035, 0.000018),
        resample=Image.Resampling.BICUBIC,
        fillcolor="#d6ccba",
    )
    transformed = transformed.rotate(-3.2, resample=Image.Resampling.BICUBIC, expand=False, fillcolor="#d6ccba")
    # Add a subtle uneven light falloff so this is not a clean digital export.
    shade = Image.new("L", (width, height), 0)
    shade_draw = ImageDraw.Draw(shade)
    for radius in range(max(width, height), 0, -40):
        alpha = max(0, 15 - radius // 170)
        shade_draw.ellipse((width // 2 - radius, height // 2 - radius, width // 2 + radius, height // 2 + radius), fill=255 - alpha)
    transformed.putalpha(shade)
    output = Image.new("RGB", (width, height), "#d6ccba")
    output.paste(transformed, mask=transformed.getchannel("A"))
    output.save(SOURCE_DIR / "SYN-04_juniper_printed_rate_card.png", optimize=True)


def create_email(items: list[dict[str, Any]]) -> None:
    message = EmailMessage()
    message["From"] = "quotes@cedarbridge.example"
    message["To"] = "buyer@sourceiq.example"
    message["Date"] = "Mon, 19 Oct 2026 10:15:00 +0530"
    message["Subject"] = "Re: Annual carton requirement - rates and delivery"
    message["Message-ID"] = "<synthetic-cb-2026-119@cedarbridge.example>"
    message.set_content(
        """Hi team,

Thanks for sending the annual carton list. We can supply the kraft grades for the
attached references. Our current indicative prices are by kilogram of finished
board/carton material, not by carton:

""" + "\n".join(
            f"{items[index]['line_code']} ({items[index]['specifications']['length_mm']}x"
            f"{items[index]['specifications']['width_mm']}x{items[index]['specifications']['height_mm']} mm): "
            f"INR {58 + (index % 6) * 3}/kg"
            for index in range(0, 30, 2)
        ) + """

Freight is extra and will be quoted once dispatch lanes and dates are agreed. We
have referred to our 2025 quotation for the other commercial terms, but that
quotation is not attached to this email. Please do not assume those old terms
are unchanged. We can discuss the paper weight after the final board drawings
are approved; no carton-specific weights are included here.

These are synthetic demonstration email contents and are not an actual supplier offer.

Regards,
Commercial Desk
Cedar Bridge Packaging (fictional)
"""
    )
    (SOURCE_DIR / "SYN-05_cedar_bridge_email.eml").write_bytes(message.as_bytes())


def create_questionnaire_documents(manifest: dict[str, Any]) -> None:
    questionnaire_truth = manifest["questionnaire_truth"]
    for vendor in VENDORS:
        code = vendor["code"]
        document = Document()
        document.add_heading(f"Supplier questionnaire — {vendor['display_name']}", 0)
        warning = document.add_paragraph()
        run = warning.add_run("SYNTHETIC DEMONSTRATION RESPONSE — NOT A REAL SUPPLIER SUBMISSION")
        run.bold = True
        run.font.color.rgb = RGBColor(185, 28, 28)
        document.add_paragraph(
            "Fictional response record generated for SourceIQ extraction testing. "
            "Supplier statements are unverified and must not be treated as independent evidence."
        )
        document.add_paragraph(f"Supplier reference: {code} · Event: Annual corrugated packaging RFQ")
        for question_code, prompt, *_rest in QUESTION_DEFINITIONS:
            document.add_heading(f"{question_code}: {prompt}", level=2)
            document.add_paragraph(questionnaire_truth[code][question_code])
        set_doc_properties(document, f"Synthetic questionnaire response {code}")
        output_path = SOURCE_DIR / f"{code}_questionnaire_response.docx"
        document.save(output_path)
        normalize_zip_timestamps(output_path)


def create_certificate(vendor: dict[str, Any]) -> None:
    path = SOURCE_DIR / f"{vendor['code']}_DEMO_CERTIFICATE_NOT_VALID.pdf"
    page_width, page_height = landscape(A4)
    doc = pymupdf.open()
    page = doc.new_page(width=page_width, height=page_height)
    page.draw_rect(page.rect + (-22, -22, 22, 22), color=(0.12, 0.28, 0.45), width=2)
    page.insert_textbox(
        pymupdf.Rect(50, 42, page_width - 50, 100),
        "DEMONSTRATION ONLY — FICTIONAL SAMPLE — NOT A VALID CERTIFICATE",
        fontsize=20,
        fontname="helv",
        color=(0.68, 0.12, 0.12),
        align=pymupdf.TEXT_ALIGN_CENTER,
    )
    page.insert_textbox(
        pymupdf.Rect(80, 145, page_width - 80, 250),
        "SAMPLE QUALITY SYSTEM DOCUMENT",
        fontsize=28,
        fontname="helv",
        color=(0.12, 0.22, 0.35),
        align=pymupdf.TEXT_ALIGN_CENTER,
    )
    page.insert_textbox(
        pymupdf.Rect(100, 270, page_width - 100, 360),
        f"Fictional entity: {vendor['legal_name']}\n"
        "This page is generated solely as a document-extraction demonstration. "
        "It does not represent an issued, accredited, valid, or independently verified certificate.",
        fontsize=15,
        fontname="helv",
        color=(0.2, 0.24, 0.28),
        align=pymupdf.TEXT_ALIGN_CENTER,
        lineheight=1.4,
    )
    page.insert_textbox(
        pymupdf.Rect(80, 395, page_width - 80, 455),
        "NO CERTIFICATION CLAIM · NO ISSUER · NO VALIDITY PERIOD · DO NOT USE FOR PROCUREMENT QUALIFICATION",
        fontsize=13,
        fontname="helv",
        color=(0.68, 0.12, 0.12),
        align=pymupdf.TEXT_ALIGN_CENTER,
    )
    doc.set_metadata(
        {
            "title": f"Demonstration-only fictional certificate for {vendor['display_name']}",
            "author": "SourceIQ synthetic fixture generator",
            "subject": "Not a valid certificate; fictional test artifact",
            "creationDate": "D:20261015090000",
            "modDate": "D:20261015090000",
        }
    )
    doc.save(path, garbage=4, deflate=True, no_new_id=True)
    doc.close()


def create_capability_statement(vendor: dict[str, Any]) -> None:
    path = SOURCE_DIR / f"{vendor['code']}_synthetic_capability_statement.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 52), "SYNTHETIC SUPPLIER CAPABILITY STATEMENT", fontsize=18, color=(0.12, 0.22, 0.35))
    page.insert_textbox(
        pymupdf.Rect(50, 78, 550, 140),
        "DEMONSTRATION FILE — FICTIONAL CLAIMS — NOT VERIFIED",
        fontsize=12,
        color=(0.68, 0.12, 0.12),
    )
    content = (
        f"Fictional supplier: {vendor['legal_name']}\n"
        f"Supplier code: {vendor['code']}\n"
        f"Fictional facility location: {vendor['city']}, {vendor['region']}\n"
        f"Supplier-stated planning capacity: {vendor['capacity']:,} finished cartons per year\n\n"
        "This synthetic capability note is provided for parsing and questionnaire evidence-link tests. "
        "It is not a real business representation, audit record, certification, or proof of capacity. "
        "Any statement requires buyer review and independent verification before real procurement use."
    )
    page.insert_textbox(
        pymupdf.Rect(55, 170, 550, 470),
        content,
        fontsize=12,
        lineheight=1.5,
        color=(0.18, 0.22, 0.28),
    )
    doc.set_metadata(
        {
            "title": f"Synthetic capability statement {vendor['code']}",
            "author": "SourceIQ synthetic fixture generator",
            "creationDate": "D:20261015090000",
            "modDate": "D:20261015090000",
        }
    )
    doc.save(path, garbage=4, deflate=True, no_new_id=True)
    doc.close()


def generate_source_documents(
    items: list[dict[str, Any]],
    historical_rates: list[Decimal],
    manifest: dict[str, Any],
) -> list[Path]:
    ensure_directories()
    create_xlsx(items, historical_rates)
    create_pdf_quote(items, historical_rates)
    create_docx_quote(
        items,
        [
            (rate * Decimal("1.17") / DEMO_FX_INR_PER_USD).quantize(CENT)
            for rate in historical_rates
        ],
    )
    create_printed_rate_card(items, historical_rates)
    create_email(items)
    create_questionnaire_documents(manifest)
    for vendor in VENDORS:
        create_certificate(vendor)
        create_capability_statement(vendor)
    return sorted(SOURCE_DIR.iterdir())


def seed_reference_data(
    items: list[dict[str, Any]],
    historical_rates: list[Decimal],
    reset: bool = False,
    database_url: str | None = None,
) -> dict[str, int | str]:
    target_database = database_url or Settings().database_url
    engine = create_database_engine(target_database)
    if reset:
        SQLModel.metadata.drop_all(engine)
        if engine.dialect.name == "sqlite":
            with engine.begin() as connection:
                connection.exec_driver_sql("DROP TABLE IF EXISTS sourcing_event")
    initialize_database(engine)
    with Session(engine) as session:
        existing = session.exec(
            select(SourcingEvent).where(SourcingEvent.seed_key == SEED_KEY)
        ).first()
        if existing and not reset:
            result = {"status": "already_seeded", "event_id": str(existing.id)}
            engine.dispose()
            return result
        if not reset and session.exec(select(Vendor)).first():
            raise RuntimeError(
                "The database contains supplier rows but no complete demo seed. "
                "Run scripts.reset_demo --confirm to restore a consistent pre-response state."
            )

        event = SourcingEvent(
            seed_key=SEED_KEY,
            title="Annual Corrugated Carton Supply — FY2026",
            objective=(
                "Source technically compliant corrugated cartons for the annual "
                "distribution requirement. Compare like-for-like offers only after "
                "buyer review of source evidence, units, terms, and eligibility."
            ),
            category="corrugated_packaging",
            status="draft",
            base_currency="INR",
            delivery_location="Buyer distribution hub, Pune region, India",
            commercial_basis="pre_tax_material_cost",
            historical_annual_spend=BASELINE_TARGET,
            historical_spend_period=HISTORICAL_PERIOD,
        )
        session.add(event)
        session.flush()
        version = RFxVersion(
            event_id=event.id,
            version_number=1,
            status="draft",
            base_currency="INR",
            delivery_location=event.delivery_location,
            commercial_basis="pre_tax_material_cost",
            commercial_terms=(
                "Synthetic buyer requirement. Taxes, freight, award constraints, "
                "and supplier qualification must be reviewed explicitly."
            ),
        )
        session.add(version)
        session.flush()

        lines: list[RFxLine] = []
        historical_records: list[HistoricalSpendRecord] = []
        for item, unit_rate in zip(items, historical_rates, strict=True):
            line = RFxLine(
                version_id=version.id,
                line_code=item["line_code"],
                description=item["description"],
                specifications_json=json.dumps(item["specifications"], sort_keys=True),
                requested_quantity=Decimal(item["requested_quantity"]),
                requested_uom=item["uom"],
                delivery_requirement=item["delivery_requirement"],
            )
            lines.append(line)
            session.add(line)
            session.flush()
            spend = (
                Decimal(item["requested_quantity"]) * unit_rate
            ).quantize(CENT, rounding=ROUND_HALF_UP)
            historical_records.append(
                HistoricalSpendRecord(
                    line_id=line.id,
                    period=HISTORICAL_PERIOD,
                    quantity=Decimal(item["requested_quantity"]),
                    uom=item["uom"],
                    unit_price=unit_rate,
                    extended_spend=spend,
                    currency="INR",
                    source_note="Synthetic historical annual ledger line; not a supplier response.",
                )
            )
        session.add_all(historical_records)
        session.add_all(
            [
                Vendor(
                    vendor_code=vendor["code"],
                    legal_name=vendor["legal_name"],
                    display_name=vendor["display_name"],
                    fictional=True,
                    city=vendor["city"],
                    region=vendor["region"],
                    annual_capacity_cartons=vendor["capacity"],
                    profile_notes=vendor["notes"],
                    active=True,
                )
                for vendor in VENDORS
            ]
        )
        session.add_all(
            [
                QuestionnaireQuestion(
                    version_id=version.id,
                    question_code=code,
                    prompt=prompt,
                    answer_type=answer_type,
                    mandatory=mandatory,
                    evidence_required=evidence_required,
                    evaluation_rule=rule,
                    display_order=index + 1,
                )
                for index, (
                    code,
                    prompt,
                    answer_type,
                    mandatory,
                    evidence_required,
                    rule,
                ) in enumerate(QUESTION_DEFINITIONS)
            ]
        )
        session.commit()
        event_id = str(event.id)
    engine.dispose()
    return {
        "status": "seeded",
        "event_id": event_id,
        "line_items": len(items),
        "vendors": len(VENDORS),
        "questions": len(QUESTION_DEFINITIONS),
        "historical_spend_inr": str(BASELINE_TARGET),
    }


def generate_all(reset_database: bool = False) -> dict[str, Any]:
    items = build_line_items()
    rates = calculate_historical_rates(items)
    manifest = build_ground_truth(items, rates)
    source_files = generate_source_documents(items, rates, manifest)
    write_ground_truth(manifest)
    seed_result = seed_reference_data(items, rates, reset=reset_database)
    return {
        "seed": seed_result,
        "source_directory": str(SOURCE_DIR),
        "source_file_count": len(source_files),
        "ground_truth": str(GROUND_TRUTH_DIR / "synthetic_ground_truth.json"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(generate_all(), indent=2))


if __name__ == "__main__":
    main()
