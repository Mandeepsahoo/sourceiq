"""Read immutable XLSX cells and prepare bounded, coordinate-preserving quotation inputs."""

import re
from datetime import date, datetime, time
from io import BytesIO
from typing import Callable
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string, range_boundaries

from app.extraction_schema import (Citation, DocumentExtraction, ExtractionIssue, Fact, ParsedSource,
                                   SourceLocation, SourceSegment, WorkbookRow, WorkbookSheet)


EXCEL_PARSER_VERSION = "xlsx.1"
MAX_SHEETS = 16
MAX_ROWS_PER_SHEET = 400
MAX_COLUMNS = 96
MAX_CELLS = 2400
MAX_SOURCE_CHARACTERS = 90_000
MAX_CELL_CHARACTERS = 3000
MAX_UNCOMPRESSED_BYTES = 32 * 1024 * 1024
MAX_BATCHES = 24
MAX_RECOVERY_BATCHES = 8
MAX_BATCH_CELLS = 300
CURRENCY_FORMAT = re.compile(r"\[\$(?P<code>[^\]-]+)(?:-[^\]]*)?\]|(?P<symbol>[₹€£¥$])|\b(?P<plain>INR|USD|EUR|GBP|JPY|CAD|AUD)\b")
NON_PRODUCT = re.compile(r"^\s*(?:sub[ -]?total|grand total|total(?: due)?|carried forward|balance due)\s*[:.]?\s*$", re.I)
BUYER_DEMAND = re.compile(r"\b(?:requested|forecast|demand|requirement(?:s)?|indicative)\b", re.I)
SUPPLIER_OFFER = re.compile(r"\b(?:offered|availability|available|bid capacity|committed)\b", re.I)
PRICE_HEADING = re.compile(r"\b(?:price|rate|tariff|unit cost|unit consideration)\b", re.I)
EXTENDED_HEADING = re.compile(r"\b(?:extended|total|aggregate|subtotal|historical|previous)\b", re.I)


def _text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    return str(value)


def _currency(number_format: str) -> str | None:
    formatting = re.sub(r"\[\$-[^\]]*\]", "", number_format)
    match = CURRENCY_FORMAT.search(formatting)
    return next((value for value in match.groups() if value), None) if match else None


def _unsupported(message: str) -> ParsedSource:
    return ParsedSource(physical_format="xlsx", segments=[], issues=[
        ExtractionIssue(code="unreadable_content", field_path=None, message=message)])


def parse_excel(content: bytes) -> ParsedSource:
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 1024 or sum(entry.file_size for entry in entries) > MAX_UNCOMPRESSED_BYTES:
                return _unsupported("The expanded XLSX exceeds the workbook processing limit.")
        with BytesIO(content) as formulas, BytesIO(content) as cache:
            workbook = load_workbook(formulas, keep_links=False, keep_vba=False)
            try:
                values = load_workbook(cache, data_only=True, keep_links=False, keep_vba=False)
                try:
                    return _workbook_cells(workbook, values)
                finally:
                    values.close()
            finally:
                workbook.close()
    except (BadZipFile, InvalidFileException, ValueError, KeyError, OSError, SyntaxError):
        return _unsupported("The workbook could not be read as an XLSX quotation. Download or upload the original again.")


def _workbook_cells(workbook, values) -> ParsedSource:
    parsed = ParsedSource(physical_format="xlsx", segments=[], issues=[])
    used = 0
    limited = len(workbook.worksheets) > MAX_SHEETS
    for sheet_index, sheet in enumerate(workbook.worksheets[:MAX_SHEETS], 1):
        if len(parsed.segments) >= MAX_CELLS or used >= MAX_SOURCE_CHARACTERS:
            limited = True
            break
        merged = list(sheet.merged_cells.ranges)
        merged_anchors = {(item.min_row, item.min_col): str(item) for item in merged}
        tables = [table.ref for table in sheet.tables.values()]
        headers = {range_boundaries(table)[1] for table in tables}
        hidden_columns = {column for dim in sheet.column_dimensions.values() if dim.hidden
                          for column in range(dim.min or 1, min(dim.max or 1, MAX_COLUMNS) + 1)}
        information = WorkbookSheet(name=sheet.title, visibility=sheet.sheet_state, rows=[], tables=tables,
                                    merged_ranges=[str(item) for item in merged])
        parsed.sheets.append(information)
        limited |= sheet.max_row > MAX_ROWS_PER_SHEET or sheet.max_column > MAX_COLUMNS
        for row_number, row in enumerate(sheet.iter_rows(max_row=min(sheet.max_row, MAX_ROWS_PER_SHEET),
                                                        max_col=min(sheet.max_column, MAX_COLUMNS)), 1):
            nonempty = [cell for cell in row if cell.value is not None]
            row_hidden = bool(sheet.row_dimensions.get(row_number) and sheet.row_dimensions[row_number].hidden)
            row_model = WorkbookRow(number=row_number, ids=[], hidden=row_hidden,
                                    header_candidate=row_number in headers or (len(nonempty) >= 3 and
                                                      all(cell.data_type == "s" for cell in nonempty)))
            information.rows.append(row_model)
            row_range = f"{nonempty[0].coordinate}:{nonempty[-1].coordinate}" if len(nonempty) > 1 else None
            for cell in nonempty:
                original = _text(cell.value)
                formula = original if cell.data_type == "f" else None
                cached_cell = values[sheet.title][cell.coordinate] if formula else None
                cached = _text(cached_cell.value) if cached_cell is not None and cached_cell.data_type != "e" else None
                text = (cached if formula else original) if cell.data_type != "e" else None
                if len(parsed.segments) >= MAX_CELLS or used + len(original or "") > MAX_SOURCE_CHARACTERS:
                    limited = True
                    break
                if len(original or "") > MAX_CELL_CHARACTERS:
                    limited = True
                    continue
                identifier = f"S{sheet_index}!{cell.coordinate}"
                row_model.ids.append(identifier)
                segment = SourceSegment(id=identifier, text=text or "", original_cell_value=original,
                    formula=formula, cached_value=cached, number_format=cell.number_format,
                    currency_symbol=_currency(cell.number_format) if text is not None and not isinstance(cell.value, bool)
                        and (cell.data_type == "n" or cached_cell is not None and cached_cell.data_type == "n") else None,
                    hidden=row_hidden or cell.column in hidden_columns or sheet.sheet_state != "visible", cell_type=cell.data_type,
                    location=SourceLocation(worksheet=sheet.title, cells=cell.coordinate,
                                            source_range=merged_anchors.get((row_number, cell.column), row_range or cell.coordinate)))
                parsed.segments.append(segment)
                used += len(original or "")
                if (formula and cached is None) or cell.data_type == "e":
                    parsed.issues.append(ExtractionIssue(code="unreadable_content", field_path=None,
                        message=f"{sheet.title}!{cell.coordinate} contains an Excel error or a formula without a usable cached value."))
            if len(parsed.segments) >= MAX_CELLS or used >= MAX_SOURCE_CHARACTERS:
                limited = True
                break
    if limited:
        parsed.issues.append(ExtractionIssue(code="partial_extraction", field_path=None,
            message="Workbook limits were reached. Review the original for cells outside the extraction bounds."))
    if not parsed.segments:
        parsed.issues.append(ExtractionIssue(code="missing_information", field_path=None, message="No populated cells were found."))
    return parsed


def _model_row(sheet: WorkbookSheet, row: WorkbookRow, cells: dict[str, SourceSegment]) -> dict:
    return {"sheet": sheet.name, "row": row.number, "hidden": row.hidden or sheet.visibility != "visible",
            "header_candidate": row.header_candidate, "cells": [
        {"id": key, "value": cells[key].text or None,
         **({"unavailable_formula_result": True} if cells[key].formula and cells[key].cached_value is None else {}),
         **({"number_format_currency": cells[key].currency_symbol} if cells[key].currency_symbol else {}),
         **({"hidden": True} if cells[key].hidden else {})} for key in row.ids]}


def excel_batches(parsed: ParsedSource) -> list[dict]:
    """Each populated row is a target once. Context labels are repeated as needed."""
    cells = {cell.id: cell for cell in parsed.segments}
    batches = []
    workbook_notes = [(sheet, row) for sheet in parsed.sheets for row in sheet.rows if 0 < len(row.ids) <= 2]
    for sheet in parsed.sheets:
        rows = [row for row in sheet.rows if row.ids]
        groups: list[list[WorkbookRow]] = []
        for row in rows:
            if not groups or len(groups[-1]) >= 10 or sum(len(item.ids) for item in groups[-1]) + len(row.ids) > 140:
                groups.append([])
            groups[-1].append(row)
        for focus in groups:
            focus_numbers = {row.number for row in focus}
            context = [row for row in rows if row.number not in focus_numbers and
                       (row.header_candidate or len(row.ids) <= 2)]
            # Prior headings near the batch take precedence when the workbook repeats column labels.
            context.sort(key=lambda row: (not row.header_candidate, abs(row.number - focus[0].number)))
            candidates = [(sheet, row) for row in context[:14]] + [(other, row) for other, row in workbook_notes if other.name != sheet.name][:8]
            remaining = MAX_BATCH_CELLS - sum(len(row.ids) for row in focus)
            contextual = []
            for other, row in candidates:
                if len(row.ids) <= remaining:
                    contextual.append(_model_row(other, row, cells))
                    remaining -= len(row.ids)
            batches.append({"focus": [_model_row(sheet, row, cells) for row in focus],
                            "context": contextual,
                            "worksheet_structure": {"tables": sheet.tables, "merged_ranges": sheet.merged_ranges[:80]}})
    return batches


def declared_prices(parsed: ParsedSource) -> dict[str, tuple[str, int]]:
    """Find quote candidates only in explicit Excel tables with an unambiguous price column."""
    positions = {(cell.location.worksheet, cell.location.cells): cell for cell in parsed.segments}
    targets = {}
    for sheet in parsed.sheets:
        cells = {cell.id: cell for cell in parsed.segments if cell.location.worksheet == sheet.name}
        for table in sheet.tables:
            first_col, first_row, last_col, last_row = range_boundaries(table)
            headings = [cell for cell in sheet.rows[first_row - 1].ids] if first_row <= len(sheet.rows) else []
            price_columns = [coordinate_from_string(cells[key].location.cells)[0] for key in headings
                             if PRICE_HEADING.search(cells[key].text) and not EXTENDED_HEADING.search(cells[key].text)
                             and first_col <= column_index_from_string(coordinate_from_string(cells[key].location.cells)[0]) <= last_col]
            if len(price_columns) != 1:
                continue
            for row in sheet.rows[first_row:min(last_row, len(sheet.rows))]:
                if any(NON_PRODUCT.fullmatch(cells[key].text) for key in row.ids if first_col <= column_index_from_string(
                        coordinate_from_string(cells[key].location.cells)[0]) <= last_col):
                    continue
                price = positions.get((sheet.name, f"{price_columns[0]}{row.number}"))
                if price and price.text and re.search(r"\d", price.text) and len(row.ids) > 1:
                    targets[price.id] = (sheet.name, row.number)
    return targets


def observed_price_ids(result: DocumentExtraction, targets: dict[str, tuple[str, int]],
                       parsed: ParsedSource, contains: Callable[[str, str], bool]) -> set[str]:
    cells = {cell.id: cell for cell in parsed.segments if cell.id in targets}
    return {citation.segment for line in result.lines if line.quoted_price and line.quoted_price.status == "stated"
            for citation in line.quoted_price.citations if citation.segment in cells
            and contains(line.quoted_price.raw_value, cells[citation.segment].text)}


def recovery_batches(batches: list[dict], missing: set[str]) -> list[dict]:
    retries = []
    for batch in batches:
        rows = [row for row in batch["focus"] if any(cell["id"] in missing for cell in row["cells"])]
        for start in range(0, len(rows), 4):
            focus = rows[start:start + 4]
            candidates = [row for row in batch["focus"] if row["header_candidate"] and row not in focus] + batch["context"]
            context = []
            remaining = MAX_BATCH_CELLS - sum(len(row["cells"]) for row in focus)
            for row in candidates:
                if len(row["cells"]) <= remaining:
                    context.append(row)
                    remaining -= len(row["cells"])
            retries.append({**batch, "focus": focus, "context": context})
    return retries[:MAX_RECOVERY_BATCHES]


def _append_unique(left, right):
    left.extend(item for item in right if item not in left)


def _merge_fields(left, right):
    if left is None:
        return right.model_copy(deep=True) if right is not None else None
    if right is None:
        return left
    for field in type(left).model_fields:
        previous, current = getattr(left, field), getattr(right, field)
        if previous is None or previous.status == "not_stated":
            setattr(left, field, current or previous)
        elif current and current.status != "not_stated" and current != previous:
            citations = list(previous.citations)
            _append_unique(citations, current.citations)
            if (previous.status, previous.raw_value) == (current.status, current.raw_value):
                setattr(left, field, previous.model_copy(update={"citations": citations}))
            else:
                setattr(left, field, Fact(status="conflicting", raw_value=None, citations=citations))
    return left


def merge_batches(parsed: ParsedSource, results: list[tuple[dict, DocumentExtraction]]) -> DocumentExtraction:
    output = DocumentExtraction(business_purposes=[], quotation_header=None, lines=[], commercial_terms=None,
        discounts=[], questionnaire_answers=[], supporting_document_facts=[], issues=[])
    identities = set()
    cells = {cell.id: cell for cell in parsed.segments}
    row_data = {(sheet.name, row.number): [cells[key] for key in row.ids] for sheet in parsed.sheets for row in sheet.rows}
    table_bounds = {sheet.name: [range_boundaries(table) for table in sheet.tables] for sheet in parsed.sheets}
    for batch, extraction in results:
        focus = {(row["sheet"], row["row"]) for row in batch["focus"]}
        output.quotation_header = _merge_fields(output.quotation_header, extraction.quotation_header)
        output.commercial_terms = _merge_fields(output.commercial_terms, extraction.commercial_terms)
        for field in ("business_purposes", "discounts", "document_notes", "questionnaire_answers", "supporting_document_facts",
                      "group_pricing_observations", "historical_references", "amendment_observations", "issues"):
            _append_unique(getattr(output, field), getattr(extraction, field))
        for line in extraction.lines:
            line = line.model_copy(deep=True)
            facts = [fact for fact in (line.quoted_price, line.raw_description, line.supplier_item_code, line.referenced_buyer_sku) if fact]
            origins = set()
            nonproduct = False
            for fact in facts:
                if fact.status != "stated":
                    continue
                for citation in fact.citations:
                    cell = cells.get(citation.segment)
                    if cell and fact.raw_value in cell.text:
                        letter, number = coordinate_from_string(cell.location.cells)
                        sheet_name = cell.location.worksheet
                        column = column_index_from_string(letter)
                        table = next((bounds for bounds in table_bounds[sheet_name] if
                                      bounds[0] <= column <= bounds[2] and bounds[1] <= number <= bounds[3]), None)
                        row_key = (sheet_name, number)
                        comparable = row_data[row_key] if table is None else [candidate for candidate in row_data[row_key]
                            if table[0] <= column_index_from_string(coordinate_from_string(candidate.location.cells)[0]) <= table[2]]
                        nonproduct |= bool(table and number == table[1]) or any(NON_PRODUCT.fullmatch(candidate.text) for candidate in comparable)
                        origins.add(row_key)
            if not origins & focus or nonproduct:
                output.issues.append(ExtractionIssue(code="invalid_source_reference", field_path=None,
                    message="A proposed quotation row lacked evidence in its target rows or cited a total row. Review the original."))
                continue
            if len(origins) != 1:
                line.issues.append("The quoted price, description or code cites different rows. Review the row association.")
            code = line.supplier_item_code or line.referenced_buyer_sku or line.raw_description
            if code and code.raw_value:
                identity = code.raw_value.strip().casefold()
                if identity in identities:
                    line.issues.append("Duplicate quotation identifier or description. Both rows were retained for buyer review.")
                identities.add(identity)
            output.lines.append(line)
    if len(output.business_purposes) > 1 and "unknown" in output.business_purposes:
        output.business_purposes.remove("unknown")
    if not output.business_purposes:
        output.business_purposes = ["unknown"]
    if not output.lines:
        output.issues.append(ExtractionIssue(code="missing_information", field_path="lines", message="No quoted lines were verified against the workbook rows."))
    return output


def validate_column_scope(parsed: ParsedSource, result: DocumentExtraction, contains: Callable[[str, str], bool]) -> None:
    """Reconcile AI observations with a price or quantity's actual worksheet column."""
    cells = {cell.id: cell for cell in parsed.segments}
    sheets = {sheet.name: sheet for sheet in parsed.sheets}
    positions = {(cell.location.worksheet, cell.location.cells): cell for cell in parsed.segments}

    def heading(cell: SourceSegment) -> SourceSegment | None:
        column, row = coordinate_from_string(cell.location.cells)
        column_index = column_index_from_string(column)
        sheet = sheets[cell.location.worksheet]
        for left, top, right, bottom in (range_boundaries(table) for table in sheet.tables):
            if left <= column_index <= right and top < row <= bottom:
                return positions.get((sheet.name, f"{column}{top}"))
        return next((reference for candidate in reversed(sheet.rows[:row - 1]) if candidate.header_candidate
                     and (reference := positions.get((sheet.name, f"{column}{candidate.number}")))), None)

    def matching_cells(fact: Fact | None) -> list[SourceSegment]:
        if not fact or fact.status != "stated":
            return []
        return [source for cite in fact.citations if (source := cells.get(cite.segment)) and contains(fact.raw_value, source.text)]

    for line in result.lines:
        if line.referenced_buyer_sku and line.referenced_buyer_sku.status == "stated" and not matching_cells(line.referenced_buyer_sku):
            line.referenced_buyer_sku = Fact(status="not_stated", raw_value=None, citations=[])
            line.issues.append("A proposed buyer SKU was withheld because it did not appear in the cited supplier cells.")
        observed = line.offered_quantity
        quantity_sources = matching_cells(observed)
        if quantity_sources:
            headings = [heading(cell) for cell in quantity_sources]
            if all(header and BUYER_DEMAND.search(header.text) and not SUPPLIER_OFFER.search(header.text) for header in headings):
                line.offered_quantity = Fact(status="not_stated", raw_value=None, citations=[])
                if line.buyer_requested_quantity is None or not matching_cells(line.buyer_requested_quantity):
                    line.buyer_requested_quantity = observed.model_copy(update={"citations": [
                        Citation(segment=cell.id, excerpt=cell.text) for cell in quantity_sources  # Source cell value.
                    ] + [Citation(segment=header.id, excerpt=header.text) for header in headings]})

        prices = matching_cells(line.quoted_price)
        if len({item.id for item in prices}) != 1:
            continue
        price_cell = prices[0]
        header = heading(price_cell)
        sources = [source for source in (header, price_cell) if source is not None]
        for name in ("original_currency", "original_pricing_unit", "pricing_basis_unit", "pricing_basis_quantity"):
            fact = getattr(line, name)
            if not fact or fact.status != "stated" or any(cite.excerpt in (cell := cells[cite.segment]).text
                    and contains(fact.raw_value, cite.excerpt) for cite in fact.citations if cite.segment in cells and cite.excerpt):
                continue
            matches = [cell for cell in sources if contains(fact.raw_value, cell.text)
                       or (name == "original_currency" and fact.raw_value == cell.currency_symbol)]
            if len(matches) == 1:
                cell = matches[0]
                excerpt = cell.text if contains(fact.raw_value, cell.text) else cell.currency_symbol
                setattr(line, name, fact.model_copy(update={"citations": [Citation(segment=cell.id, excerpt=excerpt)]}))
