import json
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Protocol

from fastapi import HTTPException
from openpyxl import Workbook

from app.models import Vendor
from app.rfx_rules import allocated_quantities, uom_key
from app.rfx_versions import IssuedRequirements, require_safe_supplier_release
from app.supplier_documents import Document, MEDIA_TYPES, read_email, validate_document


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BUYER_MAILBOX = "buyer@sourceiq.invalid"
SYNTHETIC_QUOTES = {
    "SYN-01": "SYN-01_aster_vale_quotation.xlsx",
    "SYN-02": "SYN-02_morrowline_quotation.pdf",
    "SYN-03": "SYN-03_northstar_usd_quotation.docx",
    "SYN-04": "SYN-04_juniper_printed_rate_card.png",
    "SYN-05": "SYN-05_cedar_bridge_email.eml",
}


@dataclass(frozen=True)
class Envelope:
    sender: str
    recipient: str
    subject: str
    body: str


class EmailProvider(Protocol):
    transport: str

    def invite(self, requirements: IssuedRequirements, vendor: Vendor) -> Envelope: ...


class SimulatedEmailProvider:
    transport = "simulated_email"

    def invite(self, requirements: IssuedRequirements, vendor: Vendor) -> Envelope:
        require_safe_supplier_release(requirements)
        cutoff = requirements.response_deadline.isoformat() if requirements.response_deadline else ""
        return Envelope(
            BUYER_MAILBOX, supplier_address(vendor),
            f"RFx invitation · v{requirements.version_number} · {requirements.title}"[:300],
            f"Hello {vendor.display_name},\n\n"
            f"Please submit a quotation for {requirements.title}, version {requirements.version_number}.\n"
            f"RFx reference: {requirements.event_id}\nResponse deadline: {cutoff}\n"
            f"Base currency: {requirements.base_currency}\n\n"
            "The requirement sheet, supplier questionnaire and terms are attached. "
            "You may reply in your own format and include supporting documents.\n\nSourceIQ sourcing workspace",
        )


def supplier_address(vendor: Vendor) -> str:
    return f"{vendor.vendor_code.lower()}@suppliers.sourceiq.invalid"


def _workbook(title: str, headers: list[str], rows: list[list], filename: str) -> Document:
    book = Workbook()
    sheet = book.active
    sheet.title = title
    sheet.freeze_panes = "A2"
    sheet.append(headers)
    for values in rows:
        sheet.append(values)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    sheet.auto_filter.ref = sheet.dimensions
    output = BytesIO()
    book.save(output)
    return Document(filename, MEDIA_TYPES[".xlsx"], output.getvalue(), "rfx_package")


PACKAGE_FILENAMES = ("requirements.xlsx", "supplier-questionnaire.xlsx", "commercial-terms.txt")


def invitation_package(requirements: IssuedRequirements) -> list[Document]:
    require_safe_supplier_release(requirements)
    basis = requirements.quantity_basis
    allocations = basis.allocations if basis else []
    location_totals: dict[str, list[Decimal]] = {}
    rows = []
    for line in requirements.lines:
        amounts = allocated_quantities(line.quantity, allocations) if line.quantity is not None else [None] * len(allocations)
        rows.append([line.line_code, line.description, line.quantity, line.uom, line.specifications,
                     line.delivery_requirement, line.conversion_weight_kg, *amounts])
        totals = location_totals.setdefault(uom_key(line.uom) or line.uom, [Decimal(0)] * len(allocations))
        for index, amount in enumerate(amounts):
            if amount is not None:
                totals[index] += amount
    lines = _workbook("Buyer requirements", ["SKU", "Description", "Quantity", "Unit", "Technical specifications", "Delivery requirement", "Known weight kg",
                      *(f"Indicative quantity · {row.location}" for row in allocations)], rows, PACKAGE_FILENAMES[0])
    questions = _workbook("Supplier questionnaire", ["Code", "Question", "Response type", "Mandatory", "Evidence required", "Qualification rule"],
                          [[question.question_code, question.prompt, question.answer_type, question.mandatory,
                            question.evidence_required, question.evaluation_rule] for question in requirements.questionnaire], PACKAGE_FILENAMES[1])
    terms = (
        f"{requirements.title}\nRFx: {requirements.event_id}\nPublished version: {requirements.version_number}\n"
        f"{requirements.objective}\n\nDelivery location: {requirements.delivery_location}\n"
        f"Delivery date: {requirements.delivery_date or 'See delivery requirements'}\n"
        f"Response deadline: {requirements.response_deadline.isoformat() if requirements.response_deadline else ''}\n"
        f"Base currency: {requirements.base_currency}\nCommercial basis: {requirements.commercial_basis}\n\n"
        f"{requirements.commercial_terms}\n"
    )
    if basis:
        period = {"annual": "annual", "contract": "full contract period", "one_time": "one-time purchase"}[basis.quantity_period]
        terms += f"\nQuotation quantity basis: {period}. Quote against the original quantities in the requirements sheet.\n"
        if basis.quantities_are_estimates:
            terms += "Quantities are estimates and do not constitute a minimum purchase commitment.\n"
        for total in basis.totals:
            terms += f"Estimated quotation quantity ({period}): {total.quotation_quantity.normalize():,f} {total.unit}.\n"
            if total.estimated_contract_quantity is not None:
                terms += f"Estimated quantity over {basis.contract_months} months: {total.estimated_contract_quantity.normalize():,f} {total.unit}.\n"
        if basis.allocations:
            with_locations = ", ".join(f"{row.location} {row.percent.normalize():f}%" for row in basis.allocations)
            terms += f"Indicative direct-delivery allocation: {with_locations}.\n"
            for unit, amounts in location_totals.items():
                quantities = ", ".join(f"{row.location} {amount.normalize():,f}" for row, amount in zip(allocations, amounts, strict=True))
                terms += f"Indicative {period} site quantities ({unit}): {quantities}.\n"
    return [lines, questions, Document(PACKAGE_FILENAMES[2], MEDIA_TYPES[".txt"], terms.encode(), "rfx_package")]


def requirement_digest(requirements: IssuedRequirements) -> str:
    # A different bid cutoff for a fresh demo does not change what suppliers quote.
    fields = {"objective", "category", "delivery_location", "delivery_date", "base_currency", "commercial_basis", "commercial_terms", "lines", "questionnaire"}
    data = requirements.model_dump(mode="json", include={field: True for field in fields if field != "lines"})
    data["lines"] = [line.model_dump(mode="json", exclude={"id"}) for line in requirements.lines]
    if requirements.quantity_basis is not None:
        data["quantity_basis"] = requirements.quantity_basis.model_dump(mode="json")
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def fixture_mismatch(requirements: IssuedRequirements, is_seeded_demo: bool) -> str | None:
    try:
        expected = (FIXTURES / "phase6-demo-requirements.sha256").read_text(encoding="ascii").strip()
    except OSError:
        return "The five responses below are synthetic demo fixtures. The fixture compatibility manifest is unavailable, so their values may not match this RFx. They are not supplier offers."
    if not is_seeded_demo or requirement_digest(requirements) != expected:
        return "These are synthetic demo fixture responses, not actual supplier offers. Their quoted values and terms were prepared for a different RFx and may not match this event. Review every source document before using them."
    return None


def fixture_response(vendor: Vendor) -> tuple[Envelope, list[Document]]:
    quote = SYNTHETIC_QUOTES[vendor.vendor_code]
    names = [quote, f"{vendor.vendor_code}_questionnaire_response.docx",
             f"{vendor.vendor_code}_DEMO_CERTIFICATE_NOT_VALID.pdf", f"{vendor.vendor_code}_synthetic_capability_statement.pdf"]
    roles = ["supplier_response", "questionnaire", "certificate", "technical_support"]
    try:
        documents = [validate_document(name, (FIXTURES / "source_documents" / name).read_bytes(), role)
                     for name, role in zip(names, roles, strict=True)]
    except OSError as exc:
        raise HTTPException(503, "A demo supplier document is unavailable. Restore the original fixture and retry.") from exc
    original = read_email(documents[0]) if quote.endswith(".eml") else None
    return Envelope(
        original.sender if original else supplier_address(vendor),
        original.recipient if original else BUYER_MAILBOX,
        original.subject if original else f"Quotation from {vendor.display_name}",
        original.body if original else "",
    ), [*documents, *(original.attachments if original else [])]
