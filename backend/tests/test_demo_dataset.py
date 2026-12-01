import json
import hashlib
from itertools import combinations
from decimal import Decimal
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pymupdf
from docx import Document
from openpyxl import load_workbook
from PIL import Image
from sqlalchemy import inspect
from sqlmodel import Session, select

from app.database import create_database_engine, initialize_database
from app.models import (
    Allocation,
    AnalysisRun,
    Attachment,
    AwardScenario,
    ExtractionRun,
    ExtractedQuoteLine,
    HistoricalSpendRecord,
    Invitation,
    NormalizedQuoteLine,
    QuoteTerm,
    QuestionnaireQuestion,
    QuestionnaireResponse,
    QualificationDecision,
    RFxLine,
    RFxVersion,
    SourcingEvent,
    Submission,
    Vendor,
    ReviewIssue,
    AuditEvent,
)
from scripts.generate_demo_data import (
    BASELINE_TARGET,
    GROUND_TRUTH_DIR,
    LINE_QUANTITIES,
    SOURCE_DIR,
    SEED_KEY,
    build_line_items,
    build_ground_truth,
    calculate_historical_rates,
    generate_source_documents,
    seed_reference_data,
)


BACKEND_ROOT = Path(__file__).resolve().parents[1]
GROUND_TRUTH_PATH = GROUND_TRUTH_DIR / "synthetic_ground_truth.json"


def load_ground_truth():
    return json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))


def test_synthetic_historical_quantities_and_rates_reconcile_to_40m():
    items = build_line_items()
    rates = calculate_historical_rates(items)
    expected = sum(
        (
            (Decimal(item["requested_quantity"]) * rate).quantize(Decimal("0.01"))
            for item, rate in zip(items, rates, strict=True)
        ),
        Decimal("0"),
    )

    assert len(items) == 30
    assert len({item["line_code"] for item in items}) == 30
    assert len({json.dumps(item["specifications"], sort_keys=True) for item in items}) == 30
    assert expected == BASELINE_TARGET == Decimal("40000000.00")
    assert build_ground_truth(items, rates) == load_ground_truth()


def test_seed_contains_only_pre_response_buyer_and_master_data(tmp_path):
    items = build_line_items()
    rates = calculate_historical_rates(items)
    database_url = f"sqlite:///{tmp_path / 'seed.db'}"
    seed_result = seed_reference_data(items, rates, database_url=database_url)
    engine = create_database_engine(database_url)

    with Session(engine) as session:
        event = session.exec(
            select(SourcingEvent).where(SourcingEvent.seed_key == SEED_KEY)
        ).one()
        version = session.exec(
            select(RFxVersion).where(RFxVersion.event_id == event.id)
        ).one()
        lines = session.exec(
            select(RFxLine).where(RFxLine.version_id == version.id)
        ).all()
        history = session.exec(select(HistoricalSpendRecord)).all()
        vendors = session.exec(select(Vendor)).all()
        questions = session.exec(select(QuestionnaireQuestion)).all()

        assert event.status == "draft"
        assert event.historical_annual_spend == BASELINE_TARGET
        assert len(lines) == 30
        assert len(history) == 30
        assert len(vendors) == 5
        assert all(vendor.fictional for vendor in vendors)
        assert len(questions) == 15
        assert sum((record.extended_spend for record in history), Decimal("0")) == BASELINE_TARGET
        assert sum((record.quantity for record in history), Decimal("0")) == sum(LINE_QUANTITIES)
        assert all(line.conversion_weight_kg is None for line in lines)

        # A clean demo seed must not contain responses or model-derived answers.
        empty_response_tables = [
            Invitation,
            Submission,
            Attachment,
            ExtractionRun,
            ExtractedQuoteLine,
            NormalizedQuoteLine,
            QuestionnaireResponse,
            QuoteTerm,
            QualificationDecision,
            ReviewIssue,
            AuditEvent,
            AwardScenario,
            Allocation,
            AnalysisRun,
        ]
        for model in empty_response_tables:
            assert session.exec(select(model)).all() == []

    assert seed_result["status"] == "seeded"
    assert seed_result["historical_spend_inr"] == "40000000.00"
    assert set(inspect(engine).get_table_names()) >= {
        "sourcingevent",
        "rfx_version",
        "rfx_line",
        "historical_spend_record",
        "vendor",
        "questionnaire_question",
        "submission",
        "extraction_run",
        "extracted_quote_line",
        "normalized_quote_line",
        "questionnaire_response",
        "award_scenario",
        "allocation",
    }
    engine.dispose()


def test_reset_reseeds_pre_response_state_without_deleting_source_documents(tmp_path):
    items = build_line_items()
    rates = calculate_historical_rates(items)
    database_url = f"sqlite:///{tmp_path / 'reset.db'}"
    seed_reference_data(items, rates, database_url=database_url)
    engine = create_database_engine(database_url)

    with Session(engine) as session:
        event = session.exec(select(SourcingEvent).where(SourcingEvent.seed_key == SEED_KEY)).one()
        version = session.exec(select(RFxVersion).where(RFxVersion.event_id == event.id)).one()
        vendor = session.exec(select(Vendor)).first()
        session.add(
            Submission(version_id=version.id, vendor_id=vendor.id, status="received")
        )
        session.commit()
        assert len(session.exec(select(Submission)).all()) == 1

    source_files_before = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in SOURCE_DIR.iterdir()
        if path.is_file()
    }
    seed_reference_data(items, rates, reset=True, database_url=database_url)

    with Session(engine) as session:
        assert len(session.exec(select(Submission)).all()) == 0
        assert len(session.exec(select(RFxLine)).all()) == 30
        assert len(session.exec(select(Vendor)).all()) == 5
    source_files_after = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in SOURCE_DIR.iterdir()
        if path.is_file()
    }
    assert source_files_after == source_files_before
    engine.dispose()


def test_previous_foundation_database_schema_is_migrated_without_losing_event(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'legacy.db'}"
    engine = create_database_engine(database_url)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE sourcingevent ("
            "id CHAR(32) PRIMARY KEY NOT NULL, "
            "title VARCHAR(160) NOT NULL, "
            "status VARCHAR(24) NOT NULL, "
            "created_at DATETIME NOT NULL)"
        )
        connection.exec_driver_sql(
            "INSERT INTO sourcingevent (id, title, status, created_at) "
            "VALUES (?, ?, ?, ?)",
            ("0" * 32, "Existing foundation draft", "draft", "2026-12-01 10:00:00"),
        )

    initialize_database(engine)
    with Session(engine) as session:
        event = session.exec(select(SourcingEvent)).one()
        assert event.title == "Existing foundation draft"
        assert event.updated_at is not None
        assert event.base_currency == "INR"
        assert len(session.exec(select(RFxLine)).all()) == 0
    engine.dispose()


def test_source_documents_cover_required_formats_and_variations():
    xlsx_path = SOURCE_DIR / "SYN-01_aster_vale_quotation.xlsx"
    pdf_path = SOURCE_DIR / "SYN-02_morrowline_quotation.pdf"
    docx_path = SOURCE_DIR / "SYN-03_northstar_usd_quotation.docx"
    image_path = SOURCE_DIR / "SYN-04_juniper_printed_rate_card.png"
    email_path = SOURCE_DIR / "SYN-05_cedar_bridge_email.eml"

    for path in (xlsx_path, pdf_path, docx_path, image_path, email_path):
        assert path.is_file(), f"Missing generated response source: {path.name}"

    workbook = load_workbook(xlsx_path, read_only=True, data_only=True)
    sheet = workbook["Commercial Offer"]
    headers = [cell.value for cell in sheet[7]]
    assert headers == [
        "Client material ref",
        "Board description / size",
        "Annual pcs requested",
        "Sell rate (INR / 100 pieces)",
        "Minimum production lot",
        "Dispatch lead (calendar days)",
        "Quote validity (days)",
    ]
    assert sheet.max_row == 37
    workbook.close()

    with pymupdf.open(pdf_path) as document:
        pdf_text = "\n".join(page.get_text() for page in document)
    assert pdf_text.count("ML-") == 27
    assert "further 3%" in pdf_text
    assert "complete award for all 30 RFQ lines" in pdf_text

    word = Document(docx_path)
    assert len(word.tables[0].rows) == 31
    word_text = "\n".join(paragraph.text for paragraph in word.paragraphs)
    assert "United States dollars per finished carton" in word_text
    assert "Payment is proposed at net 45 days" in word_text
    assert "Freight is quoted as included" in word_text

    with Image.open(image_path) as image:
        assert image.format == "PNG"
        assert image.width >= 1200
        assert image.height >= 1600

    parsed_email = BytesParser(policy=policy.default).parsebytes(email_path.read_bytes())
    email_text = parsed_email.get_body(preferencelist=("plain",)).get_content()
    assert "INR 58/kg" in email_text
    assert "Freight is extra" in email_text
    assert "2025 quotation" in email_text
    assert "not attached" in email_text


def test_source_document_generation_is_byte_reproducible():
    items = build_line_items()
    rates = calculate_historical_rates(items)
    manifest = build_ground_truth(items, rates)

    generate_source_documents(items, rates, manifest)
    first_hashes = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in SOURCE_DIR.iterdir()
        if path.is_file()
    }
    generate_source_documents(items, rates, manifest)
    second_hashes = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in SOURCE_DIR.iterdir()
        if path.is_file()
    }

    assert second_hashes == first_hashes


def test_questionnaires_and_supporting_docs_are_synthetic_and_not_valid_certificates():
    manifest = load_ground_truth()
    assert len(manifest["questionnaire_truth"]) == 5
    assert all(len(answers) == 15 for answers in manifest["questionnaire_truth"].values())
    assert len(list(SOURCE_DIR.glob("*_questionnaire_response.docx"))) == 5
    assert len(list(SOURCE_DIR.glob("*_synthetic_capability_statement.pdf"))) == 5
    certificate_paths = list(SOURCE_DIR.glob("*_DEMO_CERTIFICATE_NOT_VALID.pdf"))
    assert len(certificate_paths) == 5
    for path in certificate_paths:
        with pymupdf.open(path) as document:
            content = "\n".join(page.get_text() for page in document)
        normalized = " ".join(content.split())
        assert "NOT A VALID CERTIFICATE" in normalized
        assert "DO NOT USE FOR PROCUREMENT QUALIFICATION" in normalized


def test_test_only_award_design_excludes_cheapest_and_split_differs_from_single():
    manifest = load_ground_truth()
    quantities = {
        line["line_code"]: Decimal(str(line["quantity"]))
        for line in manifest["historical_lines"]
    }
    history = {
        line["line_code"]: Decimal(line["unit_price_inr"])
        for line in manifest["historical_lines"]
    }
    quotes = manifest["quote_truth"]
    qualification = manifest["qualification_fixture"]["review_assumptions_for_test_scenarios_only"]
    eligible = {"SYN-02", "SYN-03", "SYN-04"}

    # This oracle is deliberately test-only. It is not available to the API or extraction service.
    atlas_line = quotes["SYN-01"][0]
    atlas_unit_rate = Decimal(atlas_line["quoted_rate"]) / Decimal(100)
    assert atlas_unit_rate < history[atlas_line["line_code"]]
    assert manifest["quote_truth"]["SYN-01"][0]["quoted_uom"] == "per_100_pieces"
    assert qualification["SYN-01"] == "fail"
    assert (
        manifest["quote_truth"]["SYN-01"][0]["piece_definition"]
        == "One piece is one finished carton, matching the RFQ base unit."
    )

    northstar = {
        line["line_code"]: Decimal(line["quoted_rate"]) * Decimal("86.00")
        for line in quotes["SYN-03"]
    }
    single_vendor_total = sum(
        (quantities[line_code] * rate for line_code, rate in northstar.items()),
        Decimal("0"),
    )

    offers: dict[str, dict[str, Decimal]] = {
        code: {} for code in eligible
    }
    for quote in quotes["SYN-02"]:
        offers["SYN-02"][quote["line_code"]] = Decimal(quote["quoted_rate"])
    offers["SYN-03"] = northstar
    juniper_clear = [
        quote
        for quote in quotes["SYN-04"]
        if quote["expected_normalization_state"] == "normalizable_after_review"
    ]
    for quote in juniper_clear:
        offers["SYN-04"][quote["line_code"]] = Decimal(quote["quoted_rate"])

    juniper_codes = [quote["line_code"] for quote in juniper_clear]
    juniper_capacity = Decimal("91200")
    best_split: tuple[Decimal, set[str], dict[str, tuple[str, Decimal]]] | None = None
    for selected_juniper in (
        set(choice)
        for count in range(len(juniper_codes) + 1)
        for choice in combinations(juniper_codes, count)
    ):
        capacity_used = sum(
            (quantities[line_code] for line_code in selected_juniper),
            Decimal("0"),
        )
        if capacity_used > juniper_capacity:
            continue
        allocation: dict[str, tuple[str, Decimal]] = {}
        for line_code in quantities:
            if line_code in selected_juniper:
                allocation[line_code] = ("SYN-04", offers["SYN-04"][line_code])
            else:
                alternatives = [
                    (vendor_code, vendor_offers[line_code])
                    for vendor_code, vendor_offers in offers.items()
                    if vendor_code != "SYN-04" and line_code in vendor_offers
                ]
                allocation[line_code] = min(alternatives, key=lambda offer: offer[1])
        total = sum(
            (
                quantities[line_code] * rate
                for line_code, (_vendor_code, rate) in allocation.items()
            ),
            Decimal("0"),
        )
        if best_split is None or total < best_split[0]:
            best_split = (total, selected_juniper, allocation)

    assert best_split is not None
    split_total, selected_juniper, selected = best_split
    assert sum((quantities[code] for code in selected_juniper), Decimal("0")) <= juniper_capacity
    assert selected_juniper == {
        manifest["historical_lines"][index]["line_code"]
        for index in (27, 28, 29)
    }

    assert len(selected) == 30
    assert {vendor_code for vendor_code, _rate in selected.values()} == {"SYN-02", "SYN-04"}
    assert split_total < single_vendor_total

    award_expectations = json.loads(
        (GROUND_TRUTH_DIR / "award_scenario_expectations.json").read_text(encoding="utf-8")
    )
    assert award_expectations["not_for_runtime_or_award_api"] is True
    assert award_expectations["cheapest_supplier_is_not_eligible"][
        "lowest_on_each_comparable_line"
    ] is True
    assert award_expectations["single_vendor"]["vendor_code"] == "SYN-03"
    assert award_expectations["qualified_split"]["juniper_allocated_quantity"] == "91200"
    assert award_expectations["qualified_split"]["juniper_selected_line_codes"] == [
        "CTN-028",
        "CTN-029",
        "CTN-030",
    ]
    assert Decimal(award_expectations["single_vendor"]["cost_inr"]) == single_vendor_total.quantize(
        Decimal("0.01")
    )
    assert Decimal(award_expectations["qualified_split"]["cost_inr"]) == split_total.quantize(
        Decimal("0.01")
    )


def test_ground_truth_is_separate_from_runtime_application_package():
    application_sources = [
        path
        for path in (BACKEND_ROOT / "app").rglob("*.py")
        if path.is_file()
    ]
    for path in application_sources:
        content = path.read_text(encoding="utf-8")
        assert "tests.fixtures.ground_truth" not in content
        assert "synthetic_ground_truth.json" not in content

    manifest = load_ground_truth()
    assert manifest["not_for_runtime_ai_or_application_queries"] is True
    assert manifest["historical_baseline_inr"] == "40000000.00"
