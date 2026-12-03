from decimal import Decimal
from uuid import uuid4

from app.award_recommendation import propose_award
from app.comparison import ComparisonData, ComparisonLine, ComparisonOffer, ComparisonSupplier, SupplierDeliveryCoverage
from app.rfx_rules import DeliveryAllocation, allocated_quantities


def sample_data():
    event, version, line_id = uuid4(), uuid4(), uuid4()
    first, second = uuid4(), uuid4()
    suppliers = [ComparisonSupplier(vendor_id=first, vendor_name="Vendor A", vendor_code="A", response_status="received",
        revision_number=1, qualification_status="pass", ready_line_count=1, eligible_line_count=1, total_line_count=1,
        known_partial_amount=Decimal("40"), complete_estimated_amount=Decimal("40"), base_currency="INR"),
        ComparisonSupplier(vendor_id=second, vendor_name="Vendor B", vendor_code="B", response_status="received",
        revision_number=1, qualification_status="pending", ready_line_count=1, eligible_line_count=0, total_line_count=1,
        known_partial_amount=Decimal("20"), complete_estimated_amount=None, base_currency="INR")]
    offers = [ComparisonOffer(vendor_id=first, vendor_name="Vendor A", vendor_code="A", status="ready", raw_amounts=["INR 4"],
        normalized_unit_rate=Decimal("4"), estimated_line_amount=Decimal("40"), base_currency="INR", qualification_status="pass",
        eligible_for_award=True, blockers=[], excluded_terms=[], source_run_ids=[], normalization_snapshot_ids=[], correction_ids=[]),
        ComparisonOffer(vendor_id=second, vendor_name="Vendor B", vendor_code="B", status="ready", raw_amounts=["INR 2"],
        normalized_unit_rate=Decimal("2"), estimated_line_amount=Decimal("20"), base_currency="INR", qualification_status="pending",
        eligible_for_award=False, blockers=["qualification pending"], excluded_terms=[], source_run_ids=[], normalization_snapshot_ids=[], correction_ids=[])]
    line = ComparisonLine(rfx_line_id=line_id, line_code="CTN-001", description="Carton", requested_quantity=Decimal("10"),
        requested_uom="piece", offers=offers)
    return ComparisonData(event_id=event, version_id=version, rfx_title="Test RFQ", base_currency="INR", suppliers=suppliers,
        lines=[line], source_run_ids=[], normalization_snapshot_ids=[], qualification_snapshot_ids=[])


def test_award_proposal_excludes_cheapest_pending_supplier_and_reconciles_quantity():
    result = propose_award(sample_data(), "lowest_eligible_per_line")
    assert result.completeness == "complete"
    assert result.total_cost == Decimal("40")
    assert len(result.allocations) == 1
    assert result.allocations[0].vendor_code == "A"
    assert result.allocations[0].quantity == Decimal("10")
    excluded = next(item for item in result.excluded_offers if item.vendor_code == "B")
    assert excluded.line_code == "CTN-001"
    assert any("qualification pending" in reason for reason in excluded.reasons)


def test_award_proposal_single_supplier_requires_full_eligible_coverage():
    result = propose_award(sample_data(), "single_supplier")
    assert result.completeness == "complete"
    assert result.allocations[0].vendor_code == "A"


def test_award_proposal_never_treats_missing_price_or_quantity_as_zero():
    data = sample_data()
    data.lines[0].requested_quantity = None
    result = propose_award(data, "lowest_eligible_per_line")
    assert result.completeness == "partial"
    assert result.total_cost is None
    assert not result.allocations
    assert any("quantity is unknown" in message for message in result.blockers)


def test_site_quantity_splits_reconcile_and_never_claim_supplier_coverage():
    data = sample_data()
    shares = [DeliveryAllocation(location="Gurugram", percent=Decimal("40")),
              DeliveryAllocation(location="Bhiwandi", percent=Decimal("35")),
              DeliveryAllocation(location="Hyderabad", percent=Decimal("25"))]
    result = propose_award(data, "lowest_eligible_per_line", delivery_allocations=shares)
    allocation = result.allocations[0]
    assert [row.quantity for row in allocation.site_quantities] == [Decimal("4"), Decimal("4"), Decimal("2")]
    assert sum((row.quantity for row in allocation.site_quantities), Decimal("0")) == allocation.quantity
    assert {row.supplier_coverage for row in allocation.site_quantities} == {"not_assessed"}
    assert result.completeness == "partial" and result.total_cost is None
    assert any("supplier coverage at each location is not fully buyer-confirmed" in blocker for blocker in result.blockers)


def test_decimal_site_quantity_splits_reconcile_exactly():
    allocations = [DeliveryAllocation(location="A", percent=Decimal("33.3333")),
                   DeliveryAllocation(location="B", percent=Decimal("33.3333")),
                   DeliveryAllocation(location="C", percent=Decimal("33.3334"))]
    quantities = allocated_quantities(Decimal("1.2345"), allocations)
    assert sum(quantities, Decimal("0")) == Decimal("1.2345")


def test_geographic_award_uses_only_buyer_confirmed_coverage_and_can_split_suppliers():
    data = sample_data()
    first, second = data.suppliers[0], data.suppliers[1]
    first.delivery_coverage = [SupplierDeliveryCoverage(location=name, outcome="covered")
        for name in ("Gurugram", "Bhiwandi")]
    second.delivery_coverage = [SupplierDeliveryCoverage(location="Hyderabad", outcome="covered")]
    data.lines[0].offers[1].qualification_status = "pass"
    data.lines[0].offers[1].eligible_for_award = True
    data.lines[0].offers[1].minimum_order_quantity_status = "not_stated"
    shares = [DeliveryAllocation(location="Gurugram", percent=Decimal("40")),
              DeliveryAllocation(location="Bhiwandi", percent=Decimal("35")),
              DeliveryAllocation(location="Hyderabad", percent=Decimal("25"))]
    result = propose_award(data, "lowest_eligible_per_location", delivery_allocations=shares)
    assert result.completeness == "complete"
    assert result.total_cost == Decimal("36")
    assert [(row.delivery_location, row.vendor_code, row.quantity) for row in result.allocations] == [
        ("Gurugram", "A", Decimal("4")), ("Bhiwandi", "A", Decimal("4")), ("Hyderabad", "B", Decimal("2"))]
    assert sum((row.quantity for row in result.allocations), Decimal("0")) == Decimal("10")


def test_geographic_award_blocks_unknown_coverage_and_site_moq_shortfall():
    data = sample_data()
    data.suppliers[0].delivery_coverage = [SupplierDeliveryCoverage(location="Gurugram", outcome="review_required")]
    shares = [DeliveryAllocation(location="Gurugram", percent=Decimal("50")),
              DeliveryAllocation(location="Bhiwandi", percent=Decimal("50"))]
    blocked = propose_award(data, "lowest_eligible_per_location", delivery_allocations=shares)
    assert blocked.completeness == "partial" and blocked.total_cost is None
    assert any("Gurugram" in blocker for blocker in blocked.blockers)
    data.suppliers[0].delivery_coverage = [SupplierDeliveryCoverage(location=name, outcome="covered")
        for name in ("Gurugram", "Bhiwandi")]
    data.lines[0].offers[0].minimum_order_quantity = Decimal("6")
    data.lines[0].offers[0].minimum_order_quantity_status = "accepted"
    blocked_moq = propose_award(data, "lowest_eligible_per_location", delivery_allocations=shares)
    assert blocked_moq.completeness == "partial" and blocked_moq.total_cost is None
    assert any("MOQ" in blocker for blocker in blocked_moq.blockers)
