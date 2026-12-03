"""Deterministic award proposals from a pinned comparison snapshot."""
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.comparison import ComparisonData, ComparisonLine, ComparisonOffer
from app.rfx_rules import DeliveryAllocation, allocated_quantities


class SiteQuantity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: str
    percentage: Decimal
    quantity: Decimal
    supplier_coverage: Literal["covered", "not_covered", "review_required", "not_assessed"]


class ProposedAllocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rfx_line_id: UUID
    line_code: str
    vendor_id: UUID
    vendor_code: str
    quantity: Decimal
    unit_rate: Decimal
    estimated_cost: Decimal
    delivery_location: str | None = None
    site_quantities: list[SiteQuantity] = Field(default_factory=list)


class ExcludedOffer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_code: str
    vendor_id: UUID
    vendor_code: str
    delivery_location: str | None = None
    offer_status: str
    qualification_status: str
    reasons: list[str]


class AwardProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    strategy: Literal["single_supplier", "lowest_eligible_per_line", "lowest_eligible_per_location"]
    currency: str
    completeness: Literal["complete", "partial"]
    total_cost: Decimal | None
    allocations: list[ProposedAllocation]
    blockers: list[str]
    excluded_terms: list[str]
    excluded_offers: list[ExcludedOffer] = Field(default_factory=list)
    calculation_version: str = "award-proposal-1.1"


def _usable(line: ComparisonLine) -> list[ComparisonOffer]:
    return [offer for offer in line.offers if offer.eligible_for_award and offer.status == "ready"
            and offer.normalized_unit_rate is not None]


def _coverage_for(data: ComparisonData, vendor_id: UUID, location: str) -> str:
    supplier = next((row for row in data.suppliers if row.vendor_id == vendor_id), None)
    if supplier is None:
        return "not_assessed"
    coverage = next((row for row in supplier.delivery_coverage
                     if row.location.casefold() == location.casefold()), None)
    return coverage.outcome if coverage else "not_assessed"


def propose_award(data: ComparisonData, strategy: str,
                  delivery_allocations: list[DeliveryAllocation] | None = None) -> AwardProposal:
    allowed = {"single_supplier", "lowest_eligible_per_line", "lowest_eligible_per_location"}
    if strategy not in allowed:
        raise ValueError("Unsupported award strategy.")
    if not data.lines:
        return AwardProposal(strategy=strategy, currency=data.base_currency, completeness="partial", total_cost=None,
            allocations=[], blockers=["The RFx has no published line items."], excluded_terms=[])

    delivery_allocations = delivery_allocations if delivery_allocations is not None else data.delivery_allocations
    allocations: list[ProposedAllocation] = []
    chosen: list[tuple[ComparisonLine, ComparisonOffer]] = []
    blockers: list[str] = []

    if strategy == "lowest_eligible_per_location":
        if not delivery_allocations:
            blockers.append("The published RFx has no explicit warehouse allocations for geographic award.")
        for line in data.lines:
            if line.requested_quantity is None:
                blockers.append(f"{line.line_code}: requested quantity is unknown; no geographic allocation was generated.")
                continue
            quantities = allocated_quantities(line.requested_quantity, delivery_allocations)
            for site, quantity in zip(delivery_allocations, quantities, strict=True):
                if quantity == 0:
                    continue
                covered_offers: list[ComparisonOffer] = []
                statuses: list[str] = []
                moq_blocked = False
                for offer in line.offers:
                    coverage = _coverage_for(data, offer.vendor_id, site.location)
                    statuses.append(coverage)
                    if (coverage != "covered" or offer.status != "ready" or not offer.eligible_for_award
                            or offer.normalized_unit_rate is None):
                        continue
                    if offer.minimum_order_quantity_status in {"review_required", "not_assessed"}:
                        moq_blocked = True
                        continue
                    if offer.minimum_order_quantity_status == "accepted" and (
                            offer.minimum_order_quantity is None or offer.minimum_order_quantity > quantity):
                        moq_blocked = True
                        continue
                    covered_offers.append(offer)
                if not covered_offers:
                    if moq_blocked:
                        blockers.append(f"{line.line_code} · {site.location}: no covered supplier meets the reviewed MOQ for this site's quantity.")
                    elif any(status in {"not_assessed", "review_required"} for status in statuses):
                        blockers.append(f"{line.line_code} · {site.location}: supplier delivery coverage is not buyer-confirmed.")
                    else:
                        blockers.append(f"{line.line_code} · {site.location}: no eligible supplier has confirmed delivery coverage.")
                    continue
                offer = min(covered_offers, key=lambda row: (row.normalized_unit_rate, row.vendor_code.casefold()))
                amount = offer.normalized_unit_rate * quantity
                chosen.append((line, offer))
                allocations.append(ProposedAllocation(rfx_line_id=line.rfx_line_id, line_code=line.line_code,
                    vendor_id=offer.vendor_id, vendor_code=offer.vendor_code, quantity=quantity,
                    unit_rate=offer.normalized_unit_rate, estimated_cost=amount, delivery_location=site.location,
                    site_quantities=[SiteQuantity(location=site.location, percentage=site.percent,
                        quantity=quantity, supplier_coverage="covered")]))
        expected = sum(len([qty for qty in allocated_quantities(line.requested_quantity, delivery_allocations) if qty > 0])
                       for line in data.lines if line.requested_quantity is not None)
    else:
        if strategy == "lowest_eligible_per_line":
            for line in data.lines:
                offers = _usable(line)
                if offers:
                    chosen.append((line, min(offers, key=lambda offer: (offer.normalized_unit_rate, offer.vendor_code.casefold()))))
                else:
                    blockers.append(f"{line.line_code}: no buyer-qualified, normalized offer is eligible.")
        else:
            complete_suppliers = []
            for supplier in data.suppliers:
                by_line = []
                for line in data.lines:
                    offer = next((candidate for candidate in _usable(line) if candidate.vendor_id == supplier.vendor_id), None)
                    if offer is None:
                        break
                    by_line.append((line, offer))
                if len(by_line) == len(data.lines):
                    cost = sum((offer.estimated_line_amount for _, offer in by_line if offer.estimated_line_amount is not None), Decimal("0"))
                    if all(offer.estimated_line_amount is not None for _, offer in by_line):
                        complete_suppliers.append((cost, supplier.vendor_code.casefold(), by_line))
            if complete_suppliers:
                chosen = min(complete_suppliers, key=lambda item: (item[0], item[1]))[2]
            else:
                blockers.append("No single supplier has eligible normalized prices for every requested line.")
                blockers.extend(f"{line.line_code}: no complete single-supplier award is available." for line in data.lines)

        for line, offer in chosen:
            if line.requested_quantity is None:
                blockers.append(f"{line.line_code}: requested quantity is unknown; no allocation was generated.")
                continue
            amount = offer.normalized_unit_rate * line.requested_quantity
            site_amounts = allocated_quantities(line.requested_quantity, delivery_allocations)
            coverage_rows = [SiteQuantity(location=site.location, percentage=site.percent, quantity=quantity,
                supplier_coverage=_coverage_for(data, offer.vendor_id, site.location))
                for site, quantity in zip(delivery_allocations, site_amounts, strict=True)]
            allocations.append(ProposedAllocation(rfx_line_id=line.rfx_line_id, line_code=line.line_code,
                vendor_id=offer.vendor_id, vendor_code=offer.vendor_code, quantity=line.requested_quantity,
                unit_rate=offer.normalized_unit_rate, estimated_cost=amount, site_quantities=coverage_rows))
        expected = len(data.lines)

    excluded_terms = sorted({term for line, offer in chosen for term in offer.excluded_terms})
    excluded_offers: list[ExcludedOffer] = []
    selected_pairs = {(row.rfx_line_id, row.vendor_id, row.delivery_location) for row in allocations}
    for line in data.lines:
        if strategy == "lowest_eligible_per_location":
            sites = [(site.location, quantity) for site, quantity in zip(
                delivery_allocations, allocated_quantities(line.requested_quantity, delivery_allocations,)
            )] if line.requested_quantity is not None else [(site.location, None) for site in delivery_allocations]
        else:
            sites = [(None, line.requested_quantity)]
        for location, quantity in sites:
            if quantity == 0:
                continue
            winner = next((row for row in allocations if row.rfx_line_id == line.rfx_line_id
                and (location is None and row.delivery_location is None or row.delivery_location == location)), None)
            for offer in line.offers:
                if (line.rfx_line_id, offer.vendor_id, location) in selected_pairs:
                    continue
                reasons = list(offer.blockers)
                coverage = _coverage_for(data, offer.vendor_id, location) if location else None
                if location and coverage != "covered":
                    reasons.append(f"Supplier delivery coverage is {coverage.replace('_', ' ')} for {location}.")
                if offer.status != "ready":
                    reasons.append(f"Offer status is {offer.status.replace('_', ' ')}.")
                if not offer.eligible_for_award:
                    reasons.append(f"Supplier qualification or procurement eligibility is {offer.qualification_status.replace('_', ' ')}.")
                if offer.minimum_order_quantity_status in {"review_required", "not_assessed"}:
                    reasons.append("Minimum order quantity is unresolved.")
                elif (offer.minimum_order_quantity_status == "accepted" and offer.minimum_order_quantity is not None
                        and quantity is not None and offer.minimum_order_quantity > quantity):
                    reasons.append(f"Reviewed MOQ exceeds the requested quantity for this allocation ({quantity}).")
                if not reasons:
                    if winner is not None and offer.normalized_unit_rate is not None and winner.unit_rate is not None:
                        if offer.normalized_unit_rate > winner.unit_rate:
                            basis = "material unit rate" if location is None else f"material unit rate for {location}"
                            reasons.append(f"Higher eligible {basis} than the selected supplier.")
                        elif strategy == "single_supplier":
                            reasons.append("Not selected by the single-supplier scenario objective; review the complete supplier comparison.")
                        else:
                            reasons.append("Eligible offer was not selected by this scenario.")
                    else:
                        reasons.append("No feasible allocation was selected for this line and strategy.")
                excluded_offers.append(ExcludedOffer(line_code=line.line_code, vendor_id=offer.vendor_id,
                    vendor_code=offer.vendor_code, delivery_location=location, offer_status=offer.status,
                    qualification_status=offer.qualification_status, reasons=sorted(set(reasons))))
    complete = len(allocations) == expected and not blockers
    total = sum((row.estimated_cost for row in allocations), Decimal("0")) if complete else None
    if excluded_terms:
        blockers.append("Freight, tax, discounts, or other excluded commercial terms are outside this proposal's price basis.")
        complete = False
        total = None
    if delivery_allocations and strategy != "lowest_eligible_per_location":
        missing_coverage = any(site.supplier_coverage != "covered" for row in allocations for site in row.site_quantities)
        if missing_coverage:
            blockers.append("Warehouse quantities follow the published allocation, but supplier coverage at each location is not fully buyer-confirmed.")
            complete = False
            total = None
    return AwardProposal(strategy=strategy, currency=data.base_currency,
        completeness="complete" if complete else "partial", total_cost=total,
        allocations=allocations, blockers=blockers, excluded_terms=excluded_terms, excluded_offers=excluded_offers)
