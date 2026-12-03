from decimal import Decimal
from uuid import uuid4

from app.comparison import assemble_comparison


def setup_data():
    event, version, line, supplier = uuid4(), uuid4(), uuid4(), uuid4()
    canonical = [{"id": line, "line_code": "CTN-001", "description": "Carton", "requested_quantity": Decimal("100"), "requested_uom": "finished_carton"}]
    suppliers = [{"vendor_id": supplier, "vendor_name": "Supplier A", "vendor_code": "SYN-01",
        "response_status": "received", "revision_number": 2, "qualification_status": "pass", "has_processed_quote": True}]
    return event, version, line, supplier, canonical, suppliers


def test_comparison_uses_buyer_quantity_for_labeled_estimate_and_qualification_gate():
    event, version, line, supplier, canonical, suppliers = setup_data()
    offers = [{"vendor_id": supplier, "rfx_line_id": line, "status": "ready", "raw_amounts": ["INR 10"],
        "gross_normalized_unit_rate": Decimal("10.5"), "line_discount_percent_applied": Decimal("5"),
        "line_discount_amount_per_unit": Decimal("0.5"),
        "normalized_unit_rate": Decimal("10"), "source_run_ids": [uuid4()],
        "normalization_snapshot_ids": [uuid4()], "correction_ids": [], "blockers": [], "excluded_terms": ["Freight excluded"]}]
    data = assemble_comparison(event_id=event, version_id=version, rfx_title="RFQ", base_currency="INR",
        canonical_lines=canonical, supplier_rows=suppliers, offers=offers,
        source_run_ids=[], normalization_snapshot_ids=[], qualification_snapshot_ids=[])
    assert data.lines[0].offers[0].estimated_line_amount == Decimal("1000")
    assert data.lines[0].offers[0].gross_normalized_unit_rate == Decimal("10.5")
    assert data.lines[0].offers[0].line_discount_percent_applied == Decimal("5")
    assert data.lines[0].offers[0].line_discount_amount_per_unit == Decimal("0.5")
    assert data.lines[0].offers[0].eligible_for_award is True
    assert data.suppliers[0].complete_estimated_amount == Decimal("1000")


def test_pending_qualification_and_missing_offer_are_not_ranked_or_zeroed():
    event, version, _, supplier, canonical, suppliers = setup_data()
    suppliers[0]["qualification_status"] = "pending"
    data = assemble_comparison(event_id=event, version_id=version, rfx_title="RFQ", base_currency="INR",
        canonical_lines=canonical, supplier_rows=suppliers, offers=[],
        source_run_ids=[], normalization_snapshot_ids=[], qualification_snapshot_ids=[])
    offer = data.lines[0].offers[0]
    assert offer.status == "not_quoted"
    assert offer.normalized_unit_rate is None
    assert offer.estimated_line_amount is None
    assert offer.eligible_for_award is False
    assert data.suppliers[0].known_partial_amount is None
    assert data.suppliers[0].complete_estimated_amount is None


def test_unresolved_moq_blocks_award_without_hiding_the_quoted_price():
    event, version, line, supplier, canonical, suppliers = setup_data()
    offers = [{"vendor_id": supplier, "rfx_line_id": line, "status": "ready", "raw_amounts": ["INR 10"],
        "normalized_unit_rate": Decimal("10"), "minimum_order_quantity_status": "review_required",
        "source_run_ids": [], "normalization_snapshot_ids": [], "correction_ids": []}]
    data = assemble_comparison(event_id=event, version_id=version, rfx_title="RFQ", base_currency="INR",
        canonical_lines=canonical, supplier_rows=suppliers, offers=offers,
        source_run_ids=[], normalization_snapshot_ids=[], qualification_snapshot_ids=[])
    offer = data.lines[0].offers[0]
    assert offer.normalized_unit_rate == Decimal("10")
    assert offer.eligible_for_award is False
    assert "Minimum order quantity is unresolved" in " ".join(offer.blockers)
    assert data.suppliers[0].complete_estimated_amount is None


def test_accepted_moq_is_checked_against_requested_quantity():
    event, version, line, supplier, canonical, suppliers = setup_data()
    offers = [{"vendor_id": supplier, "rfx_line_id": line, "status": "ready", "raw_amounts": ["INR 10"],
        "normalized_unit_rate": Decimal("10"), "minimum_order_quantity": Decimal("120"),
        "minimum_order_quantity_status": "accepted", "source_run_ids": [],
        "normalization_snapshot_ids": [], "correction_ids": []}]
    data = assemble_comparison(event_id=event, version_id=version, rfx_title="RFQ", base_currency="INR",
        canonical_lines=canonical, supplier_rows=suppliers, offers=offers,
        source_run_ids=[], normalization_snapshot_ids=[], qualification_snapshot_ids=[])
    offer = data.lines[0].offers[0]
    assert offer.minimum_order_quantity == Decimal("120")
    assert offer.eligible_for_award is False
    assert "MOQ exceeds" in " ".join(offer.blockers)
    offers[0]["minimum_order_quantity"] = Decimal("80")
    data = assemble_comparison(event_id=event, version_id=version, rfx_title="RFQ", base_currency="INR",
        canonical_lines=canonical, supplier_rows=suppliers, offers=offers,
        source_run_ids=[], normalization_snapshot_ids=[], qualification_snapshot_ids=[])
    assert data.lines[0].offers[0].eligible_for_award is True


def test_unresolved_rows_and_duplicate_source_values_remain_explicit():
    event, version, line, supplier, canonical, suppliers = setup_data()
    suppliers[0]["has_unresolved_candidate"] = True
    offers = [{"vendor_id": supplier, "rfx_line_id": line, "status": "ready", "raw_amounts": ["10"],
        "normalized_unit_rate": Decimal("10"), "source_run_ids": [uuid4()], "normalization_snapshot_ids": [uuid4()], "correction_ids": []},
        {"vendor_id": supplier, "rfx_line_id": line, "status": "ready", "raw_amounts": ["11"],
        "normalized_unit_rate": Decimal("11"), "source_run_ids": [uuid4()], "normalization_snapshot_ids": [uuid4()], "correction_ids": []}]
    data = assemble_comparison(event_id=event, version_id=version, rfx_title="RFQ", base_currency="INR",
        canonical_lines=canonical, supplier_rows=suppliers, offers=offers,
        source_run_ids=[], normalization_snapshot_ids=[], qualification_snapshot_ids=[])
    assert data.lines[0].offers[0].status == "multiple_sources"
    assert data.lines[0].offers[0].normalized_unit_rate is None
    assert data.lines[0].offers[0].eligible_for_award is False
