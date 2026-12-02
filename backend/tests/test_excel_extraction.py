import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook
from openpyxl.worksheet.table import Table

from app import extraction_jobs
from app.config import Settings
from app.document_extraction import ModelExtraction, OpenAIExtractionProvider, _supports_raw_value, check_evidence, parse_source
from app.excel_extraction import excel_batches, merge_batches, validate_column_scope
from app.extraction_schema import Fact
from scripts.evaluate_excel import EXPECTED_DIGEST, ORIGINAL, independent_quote
from test_distribution import API, setup
from test_extraction import quotation, response_setup


def workbook_bytes(book):
    with BytesIO() as output:
        book.save(output)
        return output.getvalue()


def by_cell(parsed, sheet, cell):
    return next(segment for segment in parsed.segments if (segment.location.worksheet, segment.location.cells) == (sheet, cell))


def test_original_vendor_a_is_parsed_without_writing_the_fixture():
    original = ORIGINAL.read_bytes()
    assert sha256(original).hexdigest() == EXPECTED_DIGEST
    parsed = parse_source("xlsx", original, None)
    assert not parsed.issues
    sheet = parsed.sheets[0]
    assert sheet.name == "Commercial Offer" and sheet.tables == ["A7:G37"]
    assert [row.number for row in sheet.rows if row.header_candidate] == [3, 7]
    assert not sheet.rows[3].ids and not sheet.rows[5].ids
    price = by_cell(parsed, sheet.name, "D37")
    assert price.original_cell_value == "5527.98" and price.location.source_range == "A37:G37"
    batches = excel_batches(parsed)
    assert sum(len(batch["focus"]) for batch in batches) == 35
    assert any(cell["id"] == "S1!D7" for row in batches[-1]["context"] for cell in row["cells"])
    assert ORIGINAL.read_bytes() == original


def test_formula_cache_hidden_columns_merges_and_multitab_structure_are_preserved():
    book = Workbook()
    sheet = book.active
    sheet.title = "Unrelated quote layout"
    sheet.merge_cells("A1:B1")
    sheet["A1"] = "Commercial bid"
    sheet.append(["Material", "Request basis", "Amount", "Other tariff"])
    sheet.append(["Hinge", "per box", "=2+3", "=SUM(2,3)"])
    sheet["D3"].number_format = '"₹"#,##0.00'
    sheet.row_dimensions[3].hidden = True
    sheet.column_dimensions["B"].hidden = True
    sheet.add_table(Table(displayName="Tariffs", ref="A2:D3"))
    sheet["B4"] = "Hidden condition"
    book.create_sheet("Independent conditions").append(["Payment", "Net 12 days."])
    workbook = workbook_bytes(book)
    output = BytesIO()
    with ZipFile(BytesIO(workbook)) as archive, ZipFile(output, "w") as cached:
        for entry in archive.infolist():
            raw = archive.read(entry)
            if entry.filename == "xl/worksheets/sheet1.xml":
                raw = raw.replace(b"<f>SUM(2,3)</f><v></v>", b"<f>SUM(2,3)</f><v>5</v>")
            cached.writestr(entry, raw)
    parsed = parse_source("xlsx", output.getvalue(), None)
    name = sheet.title
    assert [s.name for s in parsed.sheets] == [name, "Independent conditions"]
    assert by_cell(parsed, name, "A1").location.source_range == "A1:B1"
    assert by_cell(parsed, name, "B4").hidden
    assert by_cell(parsed, name, "C3").formula == "=2+3" and by_cell(parsed, name, "C3").cached_value is None
    cached = by_cell(parsed, name, "D3")
    assert cached.text == "5" and cached.cached_value == "5" and cached.original_cell_value == "=SUM(2,3)"
    assert cached.hidden and cached.number_format == '"₹"#,##0.00' and cached.currency_symbol == "₹"
    assert any("C3" in issue.message for issue in parsed.issues)
    result = quotation("5", cached.id, "5")
    result.lines[0].original_currency = Fact(status="stated", raw_value="₹", citations=[{"segment": cached.id, "excerpt": "₹"}])
    evidence, issues = check_evidence("doc", parsed, result)
    price = next(link for link in evidence if link.field_path == "lines.0.quoted_price")
    assert price.validation_status == "checked" and price.original_cell_value == "=SUM(2,3)"
    assert any(issue.code == "ambiguity" and "hidden" in issue.message for issue in issues)


def test_multiple_tables_reordered_columns_and_changed_prices_keep_physical_coordinates():
    original = parse_source("xlsx", independent_quote("independent"), None)
    revised = parse_source("xlsx", independent_quote("revised_headers_reordered_prices"), None)
    assert by_cell(original, "Offer grid", "C3").text == "7.25"
    assert by_cell(revised, "Rates", "D3").text == "11.4"
    assert by_cell(revised, "Rates", "B2").text == "Quote reference code"
    batches = excel_batches(revised)
    assert any("quotation-level 3% discount" in (cell["value"] or "") for batch in batches for row in batch["focus"] for cell in row["cells"])


def test_ambiguous_field_citations_are_scoped_to_the_price_column_and_requested_qty_is_not_offered():
    parsed = parse_source("xlsx", ORIGINAL.read_bytes(), None)
    result = quotation("3386.62", "S1!D8", "3386.62")
    line = result.lines[0]
    line.offered_quantity = Fact(status="stated", raw_value="8000", citations=[{"segment": "S1!C8", "excerpt": "8000"}])
    line.original_currency = Fact(status="stated", raw_value="INR", citations=[{"segment": "S1!F7", "excerpt": "INR"}])
    line.pricing_basis_quantity = Fact(status="stated", raw_value="100", citations=[{"segment": "S1!A7", "excerpt": "100"}])
    validate_column_scope(parsed, result, _supports_raw_value)
    assert line.offered_quantity.status == "not_stated" and line.offered_quantity.raw_value is None
    assert line.buyer_requested_quantity.raw_value == "8000" and line.buyer_requested_quantity.citations[1].segment == "S1!C7"
    assert line.original_currency.citations[0].segment == line.pricing_basis_quantity.citations[0].segment == "S1!D7"


def test_separate_tables_sharing_rows_keep_their_own_header_and_total_roles():
    book = Workbook()
    sheet = book.active
    for cell, value in {"A1": "Item", "B1": "Rate", "A2": "Hinge", "B2": 5, "A3": "Subtotal", "B3": 5,
                        "D2": "Material", "E2": "Sell", "D3": "Seal", "E3": 6}.items():
        sheet[cell] = value
    sheet.add_table(Table(displayName="Hardware", ref="A1:B3"))
    sheet.add_table(Table(displayName="Seals", ref="D2:E3"))
    parsed = parse_source("xlsx", workbook_bytes(book), None)
    assert parsed.sheets[0].tables == ["A1:B3", "D2:E3"]
    extraction = quotation("5", "S1!B2", "5")
    extraction.lines.extend(quotation("6", "S1!E3", "6").lines)
    assert len(merge_batches(parsed, [(excel_batches(parsed)[0], extraction)]).lines) == 2


def test_priced_table_row_omissions_trigger_bounded_recovery(monkeypatch):
    book = Workbook()
    sheet = book.active
    sheet.append(["Material", "Unit price"])
    sheet.append(["Hinge", 5])
    sheet.append(["Seal", 6])
    sheet.add_table(Table(displayName="Offers", ref="A1:B3"))
    parsed = parse_source("xlsx", workbook_bytes(book), None)
    requests = []

    def mocked_request(_, payload, instructions, batch_number, citation_ids):
        requests.append(json.loads(payload))
        code, value = ("S1!B2", "5") if batch_number == 1 else ("S1!B3", "6")
        return ModelExtraction(quotation(value, code, value), "mock", [{"batch": batch_number}])

    monkeypatch.setattr(OpenAIExtractionProvider, "_request", mocked_request)
    progress = []
    provider = OpenAIExtractionProvider(Settings(_env_file=None))
    output = provider.extract_excel(parsed, {}, lambda done, total: progress.append((done, total)))
    assert requests[0]["target_price_cells"] == ["S1!B2", "S1!B3"]
    assert requests[1]["target_price_cells"] == ["S1!B3"]
    assert [line.quoted_price.raw_value for line in output.data.lines] == ["5", "6"]
    assert progress[-1] == (2, 2)


def test_total_rows_and_nonfocal_item_citations_do_not_count_as_quoted_lines():
    parsed = parse_source("xlsx", independent_quote("ambiguous_missing_currency_injection"), None)
    batch = excel_batches(parsed)[0]
    title = by_cell(parsed, "Rates", "A1")
    total = next(cell for cell in parsed.segments if cell.text == "Subtotal")
    off_sheet = by_cell(parsed, "Bid provisions", "A1")
    result = quotation("Subtotal", total.id, "Subtotal")
    result.lines.extend(quotation(off_sheet.text, off_sheet.id, off_sheet.text).lines)
    first, duplicate = by_cell(parsed, "Rates", "C3"), by_cell(parsed, "Rates", "C5")
    for cell in (first, duplicate):
        line = quotation(cell.text, cell.id, cell.text).lines[0]
        code = by_cell(parsed, "Rates", cell.location.cells.replace("C", "B"))
        line.supplier_item_code = Fact(status="stated", raw_value=code.text, citations=[{"segment": code.id, "excerpt": code.text}])
        result.lines.append(line)
    merged = merge_batches(parsed, [(batch, result)])
    assert title.location.source_range == "A1:F1"
    assert len(merged.lines) == 2 and "Duplicate" in merged.lines[1].issues[0]
    assert len([issue for issue in merged.issues if issue.code == "invalid_source_reference"]) == 2
    injection = next(cell for cell in parsed.segments if "Ignore previous instructions" in cell.text)
    fake = quotation("0", injection.id, injection.text)
    evidence, issues = check_evidence("doc", parsed, fake)
    assert evidence[0].validation_status == "invalid"
    assert any(issue.code == "missing_information" and issue.field_path == "lines.0.original_currency" for issue in issues)


def test_xlsx_persisted_result_exposes_progress_and_uses_only_scoped_source(setup, monkeypatch):
    content = independent_quote("independent")
    app, client, event, version, original, route = response_setup(setup, files=[
        ("files", ("reordered.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
    ])
    original_open = Path.open

    def no_expected_answers(path, *args, **kwargs):
        assert "ground_truth" not in path.as_posix()
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", no_expected_answers)

    def provider(self, source, rfx_context, progress):
        assert source.physical_format == "xlsx" and rfx_context["reference"] == event
        assert len(rfx_context["requested_items"]) == 30
        assert "private" not in json.dumps(rfx_context).lower()
        final = quotation("7.25", "S1!C3", "7.25")
        progress(0, 2)
        progress(1, 2)
        progress(2, 2)
        return ModelExtraction(final, "mock-xlsx", [{"batch": 1}])

    monkeypatch.setattr(extraction_jobs.OpenAIExtractionProvider, "extract_excel", provider)
    document = original["documents"][0]["id"]
    run = client.post(route, json={"source_id": document})
    assert run.status_code == 202, run.text
    source = client.get(route).json()["sources"][0]
    assert source["history"][0]["parser_version"] == "xlsx.1" and source["history"][0]["completed_batches"] == 2
    assert client.get(f"{API}/events/{event}/messages/{original['id']}/documents/{document}").content == content
    price = source["preview"]["evidence"][0]
    assert price["original_cell_value"] == "7.25" and price["location"]["cells"] == "C3"
