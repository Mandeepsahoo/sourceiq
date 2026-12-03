"""Persist reproducible, buyer-reviewed pre-tax normalization snapshots."""

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlmodel import Session, select

from app.models import (AuditEvent, QuoteFieldCorrection, QuoteLineFreightApplication, QuoteLineMapping, QuoteNormalizationSnapshot,
                        QuoteTermNormalizationApplication, QuoteTermReviewDecision, RFxLine, utc_now)
from app.quote_normalization import NormalizationInput, NormalizationResult, normalize_quote_line
from app.sku_mapping_api import _scope


router = APIRouter(prefix="/api/distribution/events/{event_id}/responses/{response_id}/normalizations",
                   tags=["quote-normalization"])


class FxAssumption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_index: int = Field(ge=0)
    target_per_source: Decimal = Field(gt=0)
    as_of: date
    reason: str = Field(min_length=5, max_length=1000)

    @field_validator("reason")
    @classmethod
    def nonblank_reason(cls, value: str) -> str:
        if len(value.strip()) < 5:
            raise ValueError("An FX assumption needs a meaningful reason.")
        return value.strip()


class NormalizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fx_assumptions: list[FxAssumption] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_lines(self):
        indexes = [value.line_index for value in self.fx_assumptions]
        if len(indexes) != len(set(indexes)):
            raise ValueError("Provide at most one FX assumption for each quote line.")
        return self


class NormalizationItemRead(BaseModel):
    line_index: int
    mapping_status: str
    mapping_id: UUID | None
    result: NormalizationResult
    snapshot_id: UUID | None
    applied_term_decision_id: UUID | None = None


class NormalizationWorkspaceRead(BaseModel):
    source_run_id: UUID
    base_currency: str
    items: list[NormalizationItemRead]


def _fact_raw(fact):
    return fact.raw_value if fact is not None and fact.status == "stated" else None


def _basis(line) -> str | None:
    quantity = _fact_raw(line.pricing_basis_quantity)
    unit = _fact_raw(line.pricing_basis_unit) or _fact_raw(line.original_pricing_unit)
    if quantity and unit:
        return f"per {quantity} {unit}"
    return unit or quantity


def _checked_fields(source) -> set[str]:
    try:
        evidence = json.loads(source.evidence_json or "[]")
    except (TypeError, ValueError):
        return set()
    return {entry.get("field_path") for entry in evidence
            if isinstance(entry, dict) and entry.get("validation_status") == "checked"}


def _quantity(value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        parsed = Decimal(value.replace(",", "").strip())
        return parsed if parsed.is_finite() and parsed >= 0 else None
    except (InvalidOperation, ValueError):
        return None


@router.post("/{source_run_id}", response_model=NormalizationWorkspaceRead)
def create_normalization_snapshot(event_id: UUID, response_id: UUID, source_run_id: UUID,
                                  payload: NormalizationRequest, request: Request):
    with Session(request.app.state.engine) as session:
        submission, version, source, extraction, buyer_lines = _scope(session, event_id, response_id, source_run_id)
        base_currency = version.base_currency
        assumptions = {row.line_index: row for row in payload.fx_assumptions}
        checked = _checked_fields(source)
        output: list[NormalizationItemRead] = []
        canonical_by_id = {line.id: line for line in buyer_lines}
        for index, quote in enumerate(extraction.lines):
            correction_rows = session.exec(select(QuoteFieldCorrection).where(
                QuoteFieldCorrection.source_run_id == source_run_id,
                QuoteFieldCorrection.line_index == index,
            ).order_by(QuoteFieldCorrection.created_at, QuoteFieldCorrection.id)).all()
            corrections = {row.field_name: row for row in correction_rows}
            mapping = session.exec(select(QuoteLineMapping).where(
                QuoteLineMapping.source_run_id == source_run_id,
                QuoteLineMapping.line_index == index,
            )).first()
            mapping_status = mapping.status if mapping else "unmapped"
            canonical = canonical_by_id.get(mapping.confirmed_rfx_line_id) if mapping and mapping.status == "buyer_confirmed" else None
            currency_correction = corrections.get("original_currency")
            price_correction = corrections.get("quoted_price")
            basis_correction = corrections.get("pricing_basis")
            currency = currency_correction.corrected_value if currency_correction else _fact_raw(quote.original_currency)
            currency_path = f"lines.{index}.original_currency"
            if currency is None and extraction.quotation_header:
                currency = _fact_raw(extraction.quotation_header.original_currency)
                currency_path = "quotation_header.original_currency"
            fx = assumptions.get(index)
            price = price_correction.corrected_value if price_correction else _fact_raw(quote.quoted_price)
            pricing_basis = basis_correction.corrected_value if basis_correction else _basis(quote)
            discount_decision = session.exec(select(QuoteTermReviewDecision).where(
                QuoteTermReviewDecision.source_run_id == source_run_id,
                QuoteTermReviewDecision.field_path == f"lines.{index}.item_discount",
            ).order_by(QuoteTermReviewDecision.created_at.desc(), QuoteTermReviewDecision.id.desc())).first()
            discount_application = None
            if discount_decision is not None and discount_decision.action == "accept":
                discount_application = session.exec(select(QuoteTermNormalizationApplication).where(
                    QuoteTermNormalizationApplication.decision_id == discount_decision.id,
                    QuoteTermNormalizationApplication.operation == "line_percentage_discount",
                )).first()
            freight_decision = session.exec(select(QuoteTermReviewDecision).where(
                QuoteTermReviewDecision.source_run_id == source_run_id,
                QuoteTermReviewDecision.field_path == f"lines.{index}.freight",
            ).order_by(QuoteTermReviewDecision.created_at.desc(), QuoteTermReviewDecision.id.desc())).first()
            freight_application = None
            if freight_decision is not None and freight_decision.action == "accept":
                freight_application = session.exec(select(QuoteLineFreightApplication).where(
                    QuoteLineFreightApplication.decision_id == freight_decision.id,
                )).first()
            request_data = NormalizationInput(
                mapping_status=mapping_status if mapping_status in {"buyer_confirmed", "suggested", "buyer_rejected"} else "unmatched",
                quote_price=price, currency=currency,
                pricing_basis=pricing_basis, requested_uom=canonical.requested_uom if canonical else "unknown",
                requested_quantity=canonical.requested_quantity if canonical else None,
                quoted_quantity=_quantity(_fact_raw(quote.offered_quantity)),
                fx_rate_target_per_source=fx.target_per_source if fx else None,
                fx_as_of=fx.as_of if fx else None,
                conversion_weight_kg_per_carton=canonical.conversion_weight_kg if canonical else None,
                line_discount_percent=discount_application.rate_percent if discount_application else None,
                line_freight_amount_per_unit=freight_application.amount if freight_application else None,
                line_freight_currency=freight_application.currency if freight_application else None,
                price_evidence_checked=price_correction is not None or f"lines.{index}.quoted_price" in checked,
                currency_evidence_checked=currency_correction is not None or currency_path in checked,
                pricing_basis_evidence_checked=basis_correction is not None or any(
                    f"lines.{index}.{field}" in checked for field in
                    ("original_pricing_unit", "pricing_basis_quantity", "pricing_basis_unit")),
            )
            result = normalize_quote_line(request_data, base_currency)
            snapshot = None
            if mapping is not None:
                source_values = {"line_index": index, "mapping_id": str(mapping.id),
                    "buyer_line_id": str(mapping.confirmed_rfx_line_id) if canonical else None,
                    "inputs": request_data.model_dump(mode="json"),
                    "correction_ids": {name: str(row.id) for name, row in corrections.items()},
                    "discount_review_decision_id": str(discount_decision.id) if discount_decision else None,
                    "discount_application_id": str(discount_application.id) if discount_application else None,
                    "freight_review_decision_id": str(freight_decision.id) if freight_decision else None,
                    "freight_application_id": str(freight_application.id) if freight_application else None,
                    "fx_reason": fx.reason if fx else None}
                source_json = json.dumps(source_values, sort_keys=True, separators=(",", ":"))
                result_json = result.model_dump_json()
                fingerprint = sha256((source_json + result_json).encode("utf-8")).hexdigest()
                snapshot = session.exec(select(QuoteNormalizationSnapshot).where(
                    QuoteNormalizationSnapshot.source_run_id == source_run_id,
                    QuoteNormalizationSnapshot.line_index == index,
                    QuoteNormalizationSnapshot.input_fingerprint == fingerprint,
                )).first()
                if snapshot is None:
                    snapshot = QuoteNormalizationSnapshot(source_run_id=source_run_id, line_index=index,
                        mapping_id=mapping.id, input_fingerprint=fingerprint,
                        source_values_json=source_json, result_json=result_json)
                    session.add(snapshot)
                    session.flush()
                    session.add(AuditEvent(event_id=event_id, entity_type="quote_normalization_snapshot",
                        entity_id=snapshot.id, action="normalization_calculated", actor="system",
                        after_json=json.dumps({"source_run_id": str(source_run_id), "line_index": index,
                                               "state": result.state, "calculation_version": result.calculation_version})))
            output.append(NormalizationItemRead(line_index=index, mapping_status=mapping_status,
                mapping_id=mapping.id if mapping else None, result=result,
                snapshot_id=snapshot.id if snapshot else None,
                applied_term_decision_id=(discount_decision.id if discount_application and discount_decision else
                    freight_decision.id if freight_application and freight_decision else None)))
        session.commit()
    return NormalizationWorkspaceRead(source_run_id=source_run_id, base_currency=base_currency,
                                          items=output)
