from datetime import date
from decimal import Decimal
import json

from app.quote_normalization import NormalizationInput, normalize_quote_line
from app.quote_normalization import NormalizationResult


def test_per_100_inr_price_normalizes_deterministically():
    result = normalize_quote_line(NormalizationInput(
        mapping_status="buyer_confirmed", quote_price="INR 4,200", currency="INR",
        pricing_basis="per 100 pieces", requested_uom="finished_carton",
        price_evidence_checked=True, currency_evidence_checked=True, pricing_basis_evidence_checked=True,
    ), "INR")
    assert result.state == "ready"
    assert result.normalized_unit_rate == Decimal("42.00")
    assert result.extended_amount is None
    assert any("Freight is excluded" in item for item in result.excluded_terms)
    assert any("Discounts are excluded" in item for item in result.excluded_terms)


def test_usd_requires_reviewed_currency_and_dated_explicit_fx():
    value = NormalizationInput(
        mapping_status="buyer_confirmed", quote_price="$12.50", currency="USD",
        pricing_basis="per carton", requested_uom="finished_carton",
        fx_rate_target_per_source=Decimal("83"), fx_as_of=date(2026, 12, 1),
        price_evidence_checked=True, currency_evidence_checked=True, pricing_basis_evidence_checked=True,
    )
    result = normalize_quote_line(value, "INR")
    assert result.state == "ready"
    assert result.normalized_unit_rate == Decimal("1037.50")
    assert result.fx_as_of == date(2026, 12, 1)


def test_unconfirmed_mapping_unreviewed_evidence_and_unknown_basis_stay_blocked():
    result = normalize_quote_line(NormalizationInput(
        mapping_status="suggested", quote_price="100", currency="INR",
        pricing_basis="special pack", requested_uom="finished_carton",
    ), "INR")
    assert result.state == "blocked"
    assert result.normalized_unit_rate is None
    assert len(result.blockers) >= 3


def test_kg_quote_needs_buyer_approved_sku_weight():
    data = dict(mapping_status="buyer_confirmed", quote_price="INR 200", currency="INR",
                pricing_basis="per kg", requested_uom="finished_carton",
                price_evidence_checked=True, currency_evidence_checked=True, pricing_basis_evidence_checked=True)
    blocked = normalize_quote_line(NormalizationInput(**data), "INR")
    assert blocked.state == "blocked"
    assert blocked.normalized_unit_rate is None
    ready = normalize_quote_line(NormalizationInput(**data, conversion_weight_kg_per_carton=Decimal("0.5")), "INR")
    assert ready.state == "ready"
    assert ready.normalized_unit_rate == Decimal("100.0")


def test_missing_price_is_not_zero_and_discount_never_applied():
    result = normalize_quote_line(NormalizationInput(
        mapping_status="buyer_confirmed", quote_price=None, currency="INR",
        pricing_basis="per piece", requested_uom="finished_carton",
        price_evidence_checked=True, currency_evidence_checked=True, pricing_basis_evidence_checked=True,
    ), "INR")
    assert result.source_amount is None
    assert result.normalized_unit_rate is None
    assert result.state == "blocked"
    assert any("quoted price" in blocker.lower() for blocker in result.blockers)


def test_buyer_reviewed_line_percentage_discount_is_calculated_deterministically():
    result = normalize_quote_line(NormalizationInput(
        mapping_status="buyer_confirmed", quote_price="INR 100", currency="INR",
        pricing_basis="per carton", requested_uom="finished_carton",
        line_discount_percent=Decimal("5"), price_evidence_checked=True,
        currency_evidence_checked=True, pricing_basis_evidence_checked=True,
    ), "INR")
    assert result.state == "ready"
    assert result.gross_normalized_unit_rate == Decimal("100")
    assert result.line_discount_percent_applied == Decimal("5")
    assert result.line_discount_amount_per_unit == Decimal("5")
    assert result.normalized_unit_rate == Decimal("95")
    assert not any("Discounts are excluded" in item for item in result.excluded_terms)
    assert any("Taxes remain excluded" in item for item in result.excluded_terms)


def test_exact_reviewed_per_unit_freight_is_converted_and_shown_separately():
    result = normalize_quote_line(NormalizationInput(
        mapping_status="buyer_confirmed", quote_price="INR 100", currency="INR",
        pricing_basis="per carton", requested_uom="finished_carton", quoted_quantity=Decimal("10"),
        line_discount_percent=Decimal("5"), line_freight_amount_per_unit=Decimal("2"),
        line_freight_currency="INR", price_evidence_checked=True, currency_evidence_checked=True,
        pricing_basis_evidence_checked=True,
    ), "INR")
    assert result.state == "ready"
    assert result.normalized_unit_rate == Decimal("95")
    assert result.freight_normalized_amount_per_unit == Decimal("2")
    assert result.pre_tax_landed_unit_rate == Decimal("97")
    assert result.pre_tax_landed_extended_amount == Decimal("970")
    assert not any("Freight is excluded" in item for item in result.excluded_terms)
    assert any("Taxes remain excluded" in item for item in result.excluded_terms)


def test_freight_currency_mismatch_blocks_calculation():
    result = normalize_quote_line(NormalizationInput(
        mapping_status="buyer_confirmed", quote_price="INR 100", currency="INR",
        pricing_basis="per carton", requested_uom="finished_carton",
        line_freight_amount_per_unit=Decimal("2"), line_freight_currency="USD",
        price_evidence_checked=True, currency_evidence_checked=True, pricing_basis_evidence_checked=True,
    ), "INR")
    assert result.state == "blocked"
    assert result.pre_tax_landed_unit_rate is None
    assert any("freight currency" in blocker.lower() for blocker in result.blockers)


def test_legacy_normalization_snapshot_remains_readable_after_freight_schema_addition():
    current = normalize_quote_line(NormalizationInput(
        mapping_status="buyer_confirmed", quote_price="INR 10", currency="INR",
        pricing_basis="per carton", requested_uom="finished_carton",
        price_evidence_checked=True, currency_evidence_checked=True, pricing_basis_evidence_checked=True,
    ), "INR").model_dump(mode="json")
    for field in ("freight_normalized_amount_per_unit", "pre_tax_landed_unit_rate", "pre_tax_landed_extended_amount"):
        current.pop(field)
    current["calculation_version"] = "quote-normalization-1.1"
    legacy = NormalizationResult.model_validate(json.loads(json.dumps(current)))
    assert legacy.calculation_version == "quote-normalization-1.1"
    assert legacy.freight_normalized_amount_per_unit is None


def test_negative_price_text_is_rejected_instead_of_parsed_as_positive():
    result = normalize_quote_line(NormalizationInput(
        mapping_status="buyer_confirmed", quote_price="-INR 10", currency="INR",
        pricing_basis="per carton", requested_uom="finished_carton",
        price_evidence_checked=True, currency_evidence_checked=True, pricing_basis_evidence_checked=True,
    ), "INR")
    assert result.state == "blocked"
    assert result.source_amount is None
    assert result.normalized_unit_rate is None
