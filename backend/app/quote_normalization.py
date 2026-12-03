"""Deterministic, review-gated quote normalization primitives.

This module deliberately does no AI interpretation. It calculates only when the
source price, basis, currency conversion and buyer SKU decision are explicit.
"""

from datetime import date
from decimal import Decimal, InvalidOperation
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NormalizationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mapping_status: Literal["buyer_confirmed", "suggested", "buyer_rejected", "unmatched"]
    quote_price: str | None
    currency: str | None
    pricing_basis: str | None
    requested_uom: str
    requested_quantity: Decimal | None = None
    quoted_quantity: Decimal | None = None
    fx_rate_target_per_source: Decimal | None = Field(default=None, gt=0)
    fx_as_of: date | None = None
    conversion_weight_kg_per_carton: Decimal | None = Field(default=None, gt=0)
    line_discount_percent: Decimal | None = Field(default=None, ge=0, le=100)
    line_freight_amount_per_unit: Decimal | None = Field(default=None, ge=0)
    line_freight_currency: str | None = None
    price_evidence_checked: bool = False
    currency_evidence_checked: bool = False
    pricing_basis_evidence_checked: bool = False


class NormalizationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: Literal["ready", "blocked"]
    source_amount: Decimal | None
    source_currency: str | None
    source_basis: str | None
    target_uom: str
    conversion_factor: Decimal | None
    conversion_source: str | None
    fx_rate_target_per_source: Decimal | None
    fx_as_of: date | None
    gross_normalized_unit_rate: Decimal | None
    line_discount_percent_applied: Decimal | None
    line_discount_amount_per_unit: Decimal | None
    normalized_unit_rate: Decimal | None
    freight_normalized_amount_per_unit: Decimal | None = None
    pre_tax_landed_unit_rate: Decimal | None = None
    extended_amount: Decimal | None = None
    pre_tax_landed_extended_amount: Decimal | None = None
    comparison_basis: Literal["pre_tax_net_material_cost"] = "pre_tax_net_material_cost"
    blockers: list[str]
    excluded_terms: list[str]
    calculation_version: str = "quote-normalization-1.2"


_MONEY = re.compile(r"(?<![\w.])(?:INR|USD|EUR|GBP|Rs\.?|₹|\$)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)", re.I)
_PER_N = re.compile(r"(?:per\s*)?(\d+(?:\.\d+)?)\s*(?:pcs?|pieces?|cartons?|boxes?)\b", re.I)


def _amount(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    normalized = raw.replace("−", "-")
    match = _MONEY.search(normalized)
    if not match:
        return None
    try:
        value = Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:
        return None
    if normalized[:match.start()].rstrip().endswith(("-", "(")) or normalized[:match.start()].rstrip().endswith("("):
        return None
    return value if value.is_finite() and value >= 0 else None


def _basis_factor(basis: str | None, target_uom: str, weight: Decimal | None) -> tuple[Decimal | None, str | None]:
    if not basis:
        return None, None
    text = basis.casefold().strip()
    if re.search(r"\b(kg|kilogram|kilograms)\b", text):
        if target_uom.casefold() not in {"finished_carton", "carton", "piece", "each"} or weight is None:
            return None, None
        return weight, "buyer-approved SKU conversion weight (kg per finished carton)"
    if re.search(r"\b(1000|thousand)\s*(pcs?|pieces?|cartons?|boxes?)?\b", text):
        return Decimal("0.001"), "explicit source basis per 1,000 requested units"
    if re.search(r"\b(100|hundred)\s*(pcs?|pieces?|cartons?|boxes?)?\b", text):
        return Decimal("0.01"), "explicit source basis per 100 requested units"
    if re.search(r"\b(per\s*)?(pc|pcs|piece|pieces|carton|cartons|box|boxes|each)\b", text) or text in {"1", "unit", "per unit"}:
        return Decimal("1"), "explicit unit price aligned to requested unit"
    return None, None


def normalize_quote_line(value: NormalizationInput, base_currency: str) -> NormalizationResult:
    """Calculate one comparable pre-tax material rate; never infer unknowns."""
    blockers: list[str] = []
    excluded: list[str] = []
    amount = _amount(value.quote_price)
    source_currency = value.currency.strip().upper() if value.currency and value.currency.strip() else None
    factor, conversion_source = _basis_factor(value.pricing_basis, value.requested_uom, value.conversion_weight_kg_per_carton)
    target_currency = base_currency.strip().upper()
    if value.mapping_status != "buyer_confirmed":
        blockers.append("Buyer must confirm the supplier line's canonical SKU mapping.")
    if amount is None:
        blockers.append("A valid non-negative quoted price is not available.")
    if not value.price_evidence_checked:
        blockers.append("Quoted-price source evidence requires review.")
    if not source_currency:
        blockers.append("Quoted currency is not stated.")
    elif not value.currency_evidence_checked:
        blockers.append("Currency source evidence requires review.")
    if factor is None:
        blockers.append("Pricing basis cannot be converted to the requested unit without an approved conversion.")
    elif not value.pricing_basis_evidence_checked:
        blockers.append("Pricing-basis source evidence requires review.")
    fx: Decimal | None = None
    if source_currency and source_currency == target_currency:
        fx = Decimal("1")
    elif source_currency and value.fx_rate_target_per_source is not None and value.fx_as_of is not None:
        fx = value.fx_rate_target_per_source
    elif source_currency and source_currency != target_currency:
        blockers.append("A buyer-approved FX rate and as-of date are required.")
    if value.fx_rate_target_per_source is not None and value.fx_as_of is None and source_currency != target_currency:
        blockers.append("FX rate is missing its as-of date.")
    if value.line_freight_amount_per_unit is not None and value.line_freight_currency != source_currency:
        blockers.append("Accepted line freight currency must match the quoted line currency or remain excluded for review.")
    if amount is not None and factor is not None and source_currency and fx is not None:
        gross_unit_rate = amount * factor * fx
        discount_amount = (gross_unit_rate * value.line_discount_percent / Decimal("100")
                           if value.line_discount_percent is not None else None)
        unit_rate = gross_unit_rate - discount_amount if discount_amount is not None else gross_unit_rate
        freight_unit_rate = (value.line_freight_amount_per_unit * fx
                             if value.line_freight_amount_per_unit is not None else None)
        landed_unit_rate = unit_rate + freight_unit_rate if freight_unit_rate is not None else None
    else:
        gross_unit_rate = None
        discount_amount = None
        unit_rate = None
        freight_unit_rate = None
        landed_unit_rate = None
    if value.quoted_quantity is not None and unit_rate is not None:
        extended = unit_rate * value.quoted_quantity
    else:
        extended = None
    if value.quoted_quantity is None:
        excluded.append("Extended value omitted because the supplier did not state a quoted quantity.")
    if value.line_freight_amount_per_unit is None:
        excluded.append("Freight is excluded until scope, currency, and per-unit applicability are reviewed.")
    excluded.append("Taxes remain excluded from pre-tax comparison; tax treatment and applicability require separate review.")
    if value.line_discount_percent is None:
        excluded.append("Discounts are excluded until their scope and applicability are reviewed.")
    return NormalizationResult(
        state="ready" if not blockers else "blocked", source_amount=amount,
        source_currency=source_currency, source_basis=value.pricing_basis,
        target_uom=value.requested_uom, conversion_factor=factor if not blockers or factor is not None else None,
        conversion_source=conversion_source, fx_rate_target_per_source=fx,
        fx_as_of=value.fx_as_of if source_currency != target_currency else None,
        gross_normalized_unit_rate=gross_unit_rate if not blockers else None,
        line_discount_percent_applied=value.line_discount_percent if not blockers else None,
        line_discount_amount_per_unit=discount_amount if not blockers else None,
        normalized_unit_rate=unit_rate if not blockers else None,
        freight_normalized_amount_per_unit=freight_unit_rate if not blockers else None,
        pre_tax_landed_unit_rate=landed_unit_rate if not blockers else None,
        extended_amount=extended if not blockers else None, blockers=blockers,
        pre_tax_landed_extended_amount=(landed_unit_rate * value.quoted_quantity
            if not blockers and landed_unit_rate is not None and value.quoted_quantity is not None else None),
        excluded_terms=excluded,
    )
