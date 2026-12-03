"""Deterministic comparison assembly from persisted reviewed snapshots."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.rfx_rules import DeliveryAllocation


class SupplierDeliveryCoverage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: str
    outcome: Literal["covered", "not_covered", "review_required", "not_assessed"]
    decision_id: UUID | None = None
    source_run_id: UUID | None = None
    raw_source_value: str | None = None
    reason: str | None = None


class ComparisonOffer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vendor_id: UUID
    vendor_name: str
    vendor_code: str
    status: Literal["ready", "blocked", "needs_review", "not_quoted", "not_assessed", "multiple_sources"]
    raw_amounts: list[str]
    gross_normalized_unit_rate: Decimal | None = None
    line_discount_percent_applied: Decimal | None = None
    line_discount_amount_per_unit: Decimal | None = None
    minimum_order_quantity: Decimal | None = None
    minimum_order_quantity_status: Literal["accepted", "not_stated", "not_applicable", "review_required", "not_assessed", "not_required"] = "not_required"
    normalized_unit_rate: Decimal | None
    estimated_line_amount: Decimal | None
    freight_normalized_amount_per_unit: Decimal | None = None
    pre_tax_landed_unit_rate: Decimal | None = None
    pre_tax_landed_estimated_line_amount: Decimal | None = None
    base_currency: str
    qualification_status: Literal["pass", "fail", "pending", "not_required"]
    eligible_for_award: bool
    blockers: list[str]
    excluded_terms: list[str]
    source_run_ids: list[UUID]
    normalization_snapshot_ids: list[UUID]
    correction_ids: list[UUID]


class ComparisonLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rfx_line_id: UUID
    line_code: str
    description: str
    requested_quantity: Decimal | None
    requested_uom: str
    offers: list[ComparisonOffer]


class ComparisonSupplier(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vendor_id: UUID
    vendor_name: str
    vendor_code: str
    submission_id: UUID | None = None
    message_id: UUID | None = None
    response_status: Literal["received", "no_response"]
    revision_number: int | None
    qualification_status: Literal["pass", "fail", "pending", "not_required"]
    ready_line_count: int
    eligible_line_count: int
    total_line_count: int
    known_partial_amount: Decimal | None
    complete_estimated_amount: Decimal | None
    base_currency: str
    delivery_coverage: list[SupplierDeliveryCoverage] = Field(default_factory=list)


class ComparisonData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID
    version_id: UUID
    rfx_title: str
    base_currency: str
    calculation_version: str = "comparison-1.5"
    scope: str = ("Pre-tax material cost net of accepted line discounts. Exact accepted per-unit line freight is shown separately "
        "in a pre-tax freight-inclusive rate; award scenarios still use the material rate. Taxes, fixed/vendor freight, unsupported "
        "discounts and unknown terms remain excluded. Estimated amounts use RFx quantities.")
    suppliers: list[ComparisonSupplier]
    lines: list[ComparisonLine]
    source_run_ids: list[UUID]
    normalization_snapshot_ids: list[UUID]
    qualification_snapshot_ids: list[UUID]
    delivery_allocations: list[DeliveryAllocation] = Field(default_factory=list)


def assemble_comparison(*, event_id: UUID, version_id: UUID, rfx_title: str, base_currency: str,
                        canonical_lines: list[dict], supplier_rows: list[dict], offers: list[dict],
                        source_run_ids: list[UUID], normalization_snapshot_ids: list[UUID],
                        qualification_snapshot_ids: list[UUID],
                        delivery_allocations: list[DeliveryAllocation] | None = None) -> ComparisonData:
    """Build an aligned matrix. Missing, pending and blocked offers never become zero prices."""
    offers_by_pair: dict[tuple[UUID, UUID], list[dict]] = {}
    for offer in offers:
        offers_by_pair.setdefault((offer["vendor_id"], offer["rfx_line_id"]), []).append(offer)
    result_lines: list[ComparisonLine] = []
    result_suppliers: list[ComparisonSupplier] = []
    for supplier in supplier_rows:
        vendor_id = supplier["vendor_id"]
        qualification = supplier["qualification_status"]
        ready_count = eligible_count = 0
        known_partial: Decimal | None = None
        all_ready = True
        all_eligible = True
        for line in canonical_lines:
            candidates = offers_by_pair.get((vendor_id, line["id"]), [])
            if len(candidates) == 1:
                offer = candidates[0]
                status = offer["status"]
                rate = offer.get("normalized_unit_rate") if status == "ready" else None
                blockers = list(offer.get("blockers", []))
                moq = offer.get("minimum_order_quantity")
                moq_status = offer.get("minimum_order_quantity_status", "not_required")
                if moq_status in {"review_required", "not_assessed"}:
                    blockers.append("Minimum order quantity is unresolved and requires buyer review.")
                elif moq_status == "accepted" and (moq is None or line.get("requested_quantity") is None):
                    blockers.append("The accepted MOQ or requested RFx quantity is missing; eligibility cannot be assessed.")
                elif moq_status == "accepted" and moq > line["requested_quantity"]:
                    blockers.append("Supplier MOQ exceeds the requested RFx quantity for this line.")
                if status == "ready":
                    ready_count += 1
                    amount = rate * line["requested_quantity"] if rate is not None and line["requested_quantity"] is not None else None
                    if amount is not None:
                        known_partial = (known_partial or Decimal("0")) + amount
                    else:
                        all_ready = False
                else:
                    amount = None
                    all_ready = False
                moq_eligible = moq_status in {"not_required", "not_stated", "not_applicable"} or (
                    moq_status == "accepted" and moq is not None and line.get("requested_quantity") is not None
                    and moq <= line["requested_quantity"])
                eligible = status == "ready" and qualification in {"pass", "not_required"} and moq_eligible
                all_eligible = all_eligible and eligible
                if eligible:
                    eligible_count += 1
                offers_out = ComparisonOffer(vendor_id=vendor_id, vendor_name=supplier["vendor_name"],
                    vendor_code=supplier["vendor_code"], status=status, raw_amounts=offer.get("raw_amounts", []),
                    gross_normalized_unit_rate=offer.get("gross_normalized_unit_rate"),
                    line_discount_percent_applied=offer.get("line_discount_percent_applied"),
                    line_discount_amount_per_unit=offer.get("line_discount_amount_per_unit"),
                    minimum_order_quantity=moq, minimum_order_quantity_status=moq_status,
                    normalized_unit_rate=rate, estimated_line_amount=amount, base_currency=base_currency,
                    freight_normalized_amount_per_unit=offer.get("freight_normalized_amount_per_unit"),
                    pre_tax_landed_unit_rate=offer.get("pre_tax_landed_unit_rate"),
                    pre_tax_landed_estimated_line_amount=(offer.get("pre_tax_landed_unit_rate") * line["requested_quantity"]
                        if offer.get("pre_tax_landed_unit_rate") is not None and line.get("requested_quantity") is not None else None),
                    qualification_status=qualification, eligible_for_award=eligible,
                    blockers=blockers + ([] if qualification in {"pass", "not_required"} else [f"Supplier qualification is {qualification}."]),
                    excluded_terms=offer.get("excluded_terms", []), source_run_ids=offer.get("source_run_ids", []),
                    normalization_snapshot_ids=offer.get("normalization_snapshot_ids", []), correction_ids=offer.get("correction_ids", []))
            elif len(candidates) > 1:
                all_ready = False
                all_eligible = False
                offers_out = ComparisonOffer(vendor_id=vendor_id, vendor_name=supplier["vendor_name"],
                    vendor_code=supplier["vendor_code"], status="multiple_sources", raw_amounts=[value for row in candidates for value in row.get("raw_amounts", [])],
                    normalized_unit_rate=None, estimated_line_amount=None, base_currency=base_currency,
                    qualification_status=qualification, eligible_for_award=False,
                    blockers=["Multiple source documents contain a candidate for this SKU; reconcile them before comparison."],
                    excluded_terms=[], source_run_ids=sorted({item for row in candidates for item in row.get("source_run_ids", [])}, key=str),
                    normalization_snapshot_ids=sorted({item for row in candidates for item in row.get("normalization_snapshot_ids", [])}, key=str),
                    correction_ids=sorted({item for row in candidates for item in row.get("correction_ids", [])}, key=str))
            else:
                all_ready = False
                all_eligible = False
                status = "needs_review" if supplier.get("has_unresolved_candidate") else "not_quoted" if supplier["has_processed_quote"] else "not_assessed"
                offers_out = ComparisonOffer(vendor_id=vendor_id, vendor_name=supplier["vendor_name"],
                    vendor_code=supplier["vendor_code"], status=status, raw_amounts=[],
                    normalized_unit_rate=None, estimated_line_amount=None, base_currency=base_currency,
                    qualification_status=qualification, eligible_for_award=False,
                    blockers=["An unresolved supplier row could refer to this requested line." if status == "needs_review" else "No accepted normalized offer is available for this line." if status == "not_assessed" else "No quote candidate was extracted for this requested line."],
                    excluded_terms=[], source_run_ids=[], normalization_snapshot_ids=[], correction_ids=[])
            if supplier["response_status"] == "no_response":
                offers_out.status = "not_assessed"
                offers_out.blockers = ["Supplier has not submitted a response."]
            line_bucket = next((entry for entry in result_lines if entry.rfx_line_id == line["id"]), None)
            if line_bucket is None:
                line_bucket = ComparisonLine(rfx_line_id=line["id"], line_code=line["line_code"],
                    description=line["description"], requested_quantity=line.get("requested_quantity"),
                    requested_uom=line["requested_uom"], offers=[])
                result_lines.append(line_bucket)
            line_bucket.offers.append(offers_out)
        complete_amount = known_partial if len(canonical_lines) > 0 and all_ready and all_eligible and ready_count == len(canonical_lines) and qualification in {"pass", "not_required"} else None
        result_suppliers.append(ComparisonSupplier(vendor_id=vendor_id, vendor_name=supplier["vendor_name"],
            vendor_code=supplier["vendor_code"], submission_id=supplier.get("submission_id"), response_status=supplier["response_status"],
            message_id=supplier.get("message_id"),
            revision_number=supplier.get("revision_number"), qualification_status=qualification,
            ready_line_count=ready_count, eligible_line_count=eligible_count,
            total_line_count=len(canonical_lines), known_partial_amount=known_partial,
            complete_estimated_amount=complete_amount, base_currency=base_currency,
            delivery_coverage=supplier.get("delivery_coverage", [])))
    return ComparisonData(event_id=event_id, version_id=version_id, rfx_title=rfx_title,
        base_currency=base_currency, suppliers=result_suppliers, lines=result_lines,
        source_run_ids=source_run_ids, normalization_snapshot_ids=normalization_snapshot_ids,
        qualification_snapshot_ids=qualification_snapshot_ids, delivery_allocations=delivery_allocations or [])
