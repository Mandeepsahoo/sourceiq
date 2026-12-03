"""Bounded PDF source adapter. Supplier PDF bytes are never executed or modified."""

from __future__ import annotations

import base64
import re

import pymupdf

from app.extraction_schema import Citation, DocumentExtraction, ExtractionIssue, Fact, ParsedSource, SourceLocation, SourceSegment
from app.excel_extraction import _append_unique, _merge_fields


PDF_PARSER_VERSION = "pdf.1"
MAX_PDF_BYTES = 18 * 1024 * 1024
MAX_PAGES = 12
MAX_SEGMENTS = 1800
MAX_PAGE_CHARS = 22_000
ROWS_PER_BATCH = 8
DEMAND_HEADING = re.compile(r"\b(?:annual quantity|requested|forecast|demand|requirement|indicative)\b", re.I)
OFFER_HEADING = re.compile(r"\b(?:offered|available|capacity|committed)\b", re.I)
ISO_CURRENCIES = {"INR", "USD", "EUR", "GBP", "JPY", "CAD", "AUD"}


def _issue(code: str, message: str) -> ExtractionIssue:
    return ExtractionIssue(code=code, field_path=None, message=message)


def _rect(value) -> tuple[float, float, float, float] | None:
    if value is None:
        return None
    return tuple(round(float(number), 2) for number in value)


def parse_pdf(content: bytes) -> ParsedSource:
    result = ParsedSource(physical_format="pdf", segments=[], issues=[])
    if len(content) > MAX_PDF_BYTES:
        result.issues.append(_issue("processing_limitation", "PDF exceeds the 18 MiB extraction limit."))
        return result
    if not content.startswith(b"%PDF-"):
        result.issues.append(_issue("unreadable_content", "The source is not a valid PDF file."))
        return result
    try:
        document = pymupdf.open(stream=content, filetype="pdf")
    except Exception:
        result.issues.append(_issue("unreadable_content", "The PDF could not be opened. The original remains available."))
        return result
    try:
        if document.needs_pass:
            result.issues.append(_issue("processing_limitation", "The PDF is password protected. Supply an unlocked source for extraction."))
            return result
        if document.page_count > MAX_PAGES:
            result.issues.append(_issue("partial_extraction", f"Only the first {MAX_PAGES} of {document.page_count} PDF pages can be processed."))
        for page_number in range(1, min(document.page_count, MAX_PAGES) + 1):
            try:
                page = document[page_number - 1]
            except Exception:
                result.issues.append(_issue("partial_extraction", f"PDF page {page_number} could not be opened."))
                result.pdf_pages.append({"page": page_number, "status": "failed", "segment_ids": [], "tables": []})
                continue
            page_ids: list[str] = []
            tables: list[dict] = []
            covered: list[pymupdf.Rect] = []
            count = 0

            def add(identifier: str, value: str, box=None, *, table=None) -> None:
                nonlocal count
                value = value.strip()
                if not value:
                    return
                if len(result.segments) >= MAX_SEGMENTS or count + len(value) > MAX_PAGE_CHARS:
                    return
                result.segments.append(SourceSegment(id=identifier, text=value,
                    location=SourceLocation(pdf_page=page_number, pdf_bbox=_rect(box), table=table)))
                page_ids.append(identifier)
                count += len(value)

            try:
                found = page.find_tables()
                for table_index, table in enumerate(found.tables, 1):
                    rows = table.extract()
                    table_id = f"P{page_number}T{table_index}"
                    covered.append(pymupdf.Rect(table.bbox))
                    table_rows = []
                    for row_index, (values, row) in enumerate(zip(rows, table.rows), 1):
                        row_ids = []
                        for column_index, (value, bbox) in enumerate(zip(values, row.cells), 1):
                            if value is None or bbox is None:
                                continue
                            identifier = f"{table_id}R{row_index}C{column_index}"
                            add(identifier, value, bbox, table=f"{table_id}:row{row_index}")
                            if identifier in page_ids:
                                row_ids.append(identifier)
                        if row_ids:
                            table_rows.append({"number": row_index, "ids": row_ids})
                    tables.append({"id": table_id, "rows": table_rows, "bbox": _rect(table.bbox)})
            except Exception:
                result.issues.append(_issue("partial_extraction", f"Page {page_number} table layout was unreadable; text blocks remain available."))

            try:
                blocks = page.get_text("blocks")
            except Exception:
                blocks = []
                result.issues.append(_issue("partial_extraction", f"Page {page_number} text blocks could not be read; the page image remains available."))
            for block_index, block in enumerate(blocks, 1):
                box = pymupdf.Rect(block[:4])
                if any(box.intersects(rect) and (box & rect).get_area() >= box.get_area() * .5 for rect in covered):
                    continue
                if block[6] == 0:
                    add(f"P{page_number}B{block_index}", block[4], box)
            usable = sum(len(result.segments[index].text) for index in range(len(result.segments))
                         if result.segments[index].location.pdf_page == page_number)
            visual = usable < 80
            if visual:
                add(f"P{page_number}VISUAL", "[Visual PDF page; no verified machine-readable text]", None)
                result.issues.append(_issue("partial_extraction", f"Page {page_number} requires visual interpretation; values from the image need buyer verification."))
            if not page_ids:
                result.issues.append(_issue("partial_extraction", f"Page {page_number} could not be represented within extraction limits."))
            if len(result.segments) >= MAX_SEGMENTS or count >= MAX_PAGE_CHARS:
                result.issues.append(_issue("partial_extraction", f"Page {page_number} exceeded the PDF text limit."))
            result.pdf_pages.append({"page": page_number, "status": "visual_review" if visual else "parsed", "segment_ids": page_ids,
                                     "tables": tables, "width": round(page.rect.width, 2), "height": round(page.rect.height, 2)})
    finally:
        document.close()
    if not result.segments:
        result.issues.append(_issue("unreadable_content", "No PDF page content was available for extraction."))
    return result


def render_page_png(content: bytes, page_number: int) -> bytes:
    with pymupdf.open(stream=content, filetype="pdf") as document:
        page = document[page_number - 1]
        scale = min(1.5, 1800 / max(page.rect.width, page.rect.height, 1))
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        image = pixmap.tobytes("png")
    return image


def render_page(content: bytes, page_number: int) -> str:
    return "data:image/png;base64," + base64.b64encode(render_page_png(content, page_number)).decode("ascii")


def pdf_batches(parsed: ParsedSource) -> list[dict]:
    segments = {item.id: item for item in parsed.segments}
    batches = []
    for page in parsed.pdf_pages:
        tables = page["tables"]
        table_ids = {id_ for table in tables for row in table["rows"] for id_ in row["ids"]}
        context = [segments[id_] for id_ in page["segment_ids"] if id_ not in table_ids]
        if tables:
            for table in tables:
                rows = table["rows"]
                if not rows:
                    continue
                header = [segments[id_] for id_ in rows[0]["ids"]]
                for start in range(1, len(rows), ROWS_PER_BATCH):
                    chunk = rows[start:start + ROWS_PER_BATCH]
                    batches.append({"page": page["page"], "table": table["id"], "focus":
                        [{"row": row["number"], "cells": [{"id": id_, "text": segments[id_].text} for id_ in row["ids"]]} for row in chunk],
                        "context": [{"id": item.id, "text": item.text} for item in [*header, *context]],
                        "visual": page["status"] == "visual_review"})
        else:
            batches.append({"page": page["page"], "table": None, "focus": [],
                            "context": [{"id": item.id, "text": item.text} for item in context],
                            "visual": page["status"] == "visual_review"})
    return batches


def priced_pdf_rows(parsed: ParsedSource) -> set[tuple[int, str, int]]:
    cells = {item.id: item for item in parsed.segments}
    targets = set()
    for page in parsed.pdf_pages:
        for table in page["tables"]:
            if not table["rows"]:
                continue
            headers = table["rows"][0]["ids"]
            price_columns = {re.search(r"C\d+$", id_)[0] for id_ in headers
                             if re.search(r"C\d+$", id_) and re.search(r"\b(?:quoted|price|rate|tariff)\b", cells[id_].text, re.I)
                             and not re.search(r"\b(?:total|extended|aggregate)\b", cells[id_].text, re.I)}
            for row in table["rows"][1:]:
                values = [cells[id_].text for id_ in row["ids"]]
                if any(re.fullmatch(r"\s*(?:sub[ -]?total|grand total|total(?: due)?|balance due)\s*", value, re.I)
                       for value in values):
                    continue
                if any(re.search(r"C\d+$", id_) and re.search(r"C\d+$", id_)[0] in price_columns and cells[id_].text.strip()
                       for id_ in row["ids"]):
                    targets.add((page["page"], table["id"], row["number"]))
    return targets


def observed_pdf_rows(parsed: ParsedSource, result: DocumentExtraction) -> set[tuple[int, str, int]]:
    cells = {item.id: item for item in parsed.segments}
    observed = set()
    for line in result.lines:
        fact = line.quoted_price
        if not fact or fact.status != "stated":
            continue
        for citation in fact.citations:
            cell = cells.get(citation.segment)
            match = re.fullmatch(r"(P\d+T\d+)R(\d+)C\d+", citation.segment)
            if cell and match and fact.raw_value in cell.text:
                observed.add((cell.location.pdf_page, match[1], int(match[2])))
    return observed


def pdf_recovery_batches(batches: list[dict], missing: set[tuple[int, str, int]]) -> list[dict]:
    result = []
    for batch in batches:
        focus = [row for row in batch["focus"] if (batch["page"], batch["table"], row["row"]) in missing]
        for start in range(0, len(focus), 4):
            result.append({**batch, "focus": focus[start:start + 4]})
    return result[:8]


def merge_pdf_batches(parsed: ParsedSource, results: list[tuple[dict, DocumentExtraction]]) -> DocumentExtraction:
    output = DocumentExtraction(business_purposes=[], quotation_header=None, lines=[], commercial_terms=None,
        discounts=[], questionnaire_answers=[], supporting_document_facts=[], issues=[])
    segments = {item.id: item for item in parsed.segments}
    seen_rows: dict[tuple[int, str], tuple[str | None, str | None]] = {}
    seen_items: set[str] = set()
    annual_quantity_reclassified = False
    unsupported_buyer_sku = False
    unsupported_numeric_basis = False
    for batch, result in results:
        output.quotation_header = _merge_fields(output.quotation_header, result.quotation_header)
        output.commercial_terms = _merge_fields(output.commercial_terms, result.commercial_terms)
        for field in ("business_purposes", "discounts", "document_notes", "questionnaire_answers", "supporting_document_facts",
                      "group_pricing_observations", "historical_references", "amendment_observations"):
            _append_unique(getattr(output, field), getattr(result, field))
        for issue in result.issues:
            if batch["table"] is None and issue.code == "partial_extraction" and re.search(
                    r"no (?:quoted |product )?rows? (?:are |were )?(?:present|provided)", issue.message, re.I):
                continue
            if issue.field_path and issue.field_path.startswith("lines."):
                output.issues.append(issue.model_copy(update={"field_path": None,
                    "message": f"PDF page {batch['page']} group observation: {issue.message}"}))
            elif issue not in output.issues:
                output.issues.append(issue)
        allowed_rows = {(batch["page"], f"{batch['table']}:row{row['row']}") for row in batch["focus"]}
        for line in result.lines:
            def literal_source(fact: Fact | None) -> bool:
                return fact is None or fact.status != "stated" or any(
                    citation.segment in segments and fact.raw_value in segments[citation.segment].text
                    for citation in fact.citations)
            if not literal_source(line.quoted_price) or not literal_source(line.supplier_item_code):
                output.issues.append(_issue("invalid_source_reference",
                    "A proposed PDF row had a price or supplier item code unsupported by its cited cells; it was withheld for review."))
                continue
            anchors = [citation.segment for fact in (line.quoted_price, line.supplier_item_code, line.raw_description)
                       if fact and fact.status == "stated" for citation in fact.citations]
            rows = {(segments[id_].location.pdf_page, segments[id_].location.table) for id_ in anchors
                    if id_ in segments and segments[id_].location.table}
            if batch["table"] and (len(rows) != 1 or not rows <= allowed_rows):
                output.issues.append(_issue("invalid_source_reference", "A proposed PDF quotation row lacked a consistent focus-row citation."))
                continue
            if rows:
                row = next(iter(rows))
                values = ((line.supplier_item_code.raw_value if line.supplier_item_code else None),
                          (line.quoted_price.raw_value if line.quoted_price else None))
                if row in seen_rows:
                    if seen_rows[row] == values:
                        continue
                    line.issues.append("Conflicting observations from the same PDF row; review both before using either.")
                seen_rows[row] = values
                row_cells = next((item for table in parsed.pdf_pages[row[0] - 1]["tables"] for item in table["rows"]
                                  if row[1] == f"{table['id']}:row{item['number']}"), None)
                if row_cells and any(re.fullmatch(r"\s*(?:sub[ -]?total|grand total|total(?: due)?|balance due|supplier item|item code)\s*", segments[id_].text, re.I)
                                     for id_ in row_cells["ids"]):
                    output.issues.append(_issue("invalid_source_reference", "A proposed PDF quotation was a header or total row."))
                    continue
            elif batch["table"]:
                continue
            buyer_code = line.referenced_buyer_sku
            if buyer_code and buyer_code.status == "stated" and not any(
                    citation.segment in segments and buyer_code.raw_value in segments[citation.segment].text
                    for citation in buyer_code.citations):
                line.referenced_buyer_sku = None
                unsupported_buyer_sku = True
            if line.quoted_price and line.quoted_price.status == "stated" and (
                    line.original_currency is None or line.original_currency.status == "not_stated"):
                for citation in line.quoted_price.citations:
                    match = re.fullmatch(r"(P\d+T\d+)R\d+(C\d+)", citation.segment)
                    header = segments.get(f"{match[1]}R1{match[2]}") if match else None
                    codes = ISO_CURRENCIES & set(re.findall(r"\b[A-Z]{3}\b", header.text)) if header else set()
                    if len(codes) == 1:
                        currency = next(iter(codes))
                        line.original_currency = Fact(status="stated", raw_value=currency,
                            citations=[Citation(segment=header.id, excerpt=header.text)])
                        break
            basis = line.pricing_basis_quantity
            if basis and basis.status == "stated" and not any(
                    citation.segment in segments and (
                        segments[citation.segment].id.endswith("VISUAL") or
                        bool(re.search(r"(?<![\d.,])" + re.escape(basis.raw_value) + r"(?![\d.,])",
                                       segments[citation.segment].text)))
                    for citation in basis.citations):
                line.pricing_basis_quantity = Fact(status="not_stated", raw_value=None, citations=[])
                unsupported_numeric_basis = True
            offered = line.offered_quantity
            if offered and offered.status == "stated":
                demand_header = None
                for citation in offered.citations:
                    cell = segments.get(citation.segment)
                    match = re.fullmatch(r"(P\d+T\d+)R\d+(C\d+)", citation.segment)
                    if cell and match:
                        header = segments.get(f"{match[1]}R1{match[2]}")
                        if header and DEMAND_HEADING.search(header.text) and not OFFER_HEADING.search(header.text):
                            demand_header = header
                if demand_header:
                    if line.buyer_requested_quantity is None or line.buyer_requested_quantity.status == "not_stated":
                        line.buyer_requested_quantity = offered.model_copy(deep=True)
                        line.buyer_requested_quantity.citations.append(Citation(segment=demand_header.id, excerpt=demand_header.text))
                    line.offered_quantity = Fact(status="not_stated", raw_value=None, citations=[])
                    annual_quantity_reclassified = True
            code = line.supplier_item_code or line.referenced_buyer_sku or line.raw_description
            if code and code.raw_value:
                key = code.raw_value.casefold().strip()
                if key in seen_items:
                    line.issues.append("Duplicate product identifier; both observations require buyer review.")
                seen_items.add(key)
            output.lines.append(line)
    if "unknown" in output.business_purposes and len(output.business_purposes) > 1:
        output.business_purposes.remove("unknown")
    if not output.business_purposes:
        output.business_purposes = ["unknown"]
    if annual_quantity_reclassified:
        output.issues.append(ExtractionIssue(code="ambiguity", field_path="lines",
            message="The PDF's annual quantity column was retained as a reference quantity; supplier-offered volume was not established."))
    if unsupported_buyer_sku:
        output.issues.append(ExtractionIssue(code="ambiguity", field_path="lines",
            message="Proposed buyer SKU references without literal PDF evidence were withheld; supplier item codes remain available."))
    if unsupported_numeric_basis:
        output.issues.append(ExtractionIssue(code="invalid_source_reference", field_path="lines",
            message="An AI-proposed numeric price basis was absent from cited PDF text and was withheld. Review the original price heading."))
    return output
