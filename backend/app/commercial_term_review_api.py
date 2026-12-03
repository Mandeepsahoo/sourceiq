"""Evidence-gated buyer review of supplier-level and line-level commercial observations."""
import json
import re
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import Session, select

from app.extraction_schema import DocumentExtraction, Fact
from app.models import (AuditEvent, QuoteLineMapping, QuoteLineMoqApplication,
                        QuoteLineFreightApplication, QuoteTermNormalizationApplication,
                        QuoteTermReviewDecision, RFxLine)
from app.sku_mapping_api import _scope

router = APIRouter(prefix="/api/distribution/events/{event_id}/responses/{response_id}/commercial-terms", tags=["commercial-term-review"])


class DiscountApplicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["line_percentage_discount"]
    rate_percent: Decimal = Field(ge=0, le=100)


class MoqApplicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["line_minimum_order_quantity"]
    quantity: Decimal = Field(gt=0)
    uom: str = Field(min_length=1, max_length=40)


class FreightApplicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["line_freight_per_unit"]
    amount: Decimal = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    uom: str = Field(min_length=1, max_length=40)


TermNormalizationApplicationRequest = DiscountApplicationRequest | MoqApplicationRequest | FreightApplicationRequest


class TermDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field_path: str = Field(min_length=1, max_length=240)
    action: Literal["accept", "reject", "defer"]
    scope: Literal["line", "product_group", "quotation", "supplier", "unknown"] = "unknown"
    applicability: str = Field(default="", max_length=1000)
    reason: str = Field(min_length=5, max_length=1000)
    actor: str = Field(default="Category Buyer", min_length=1, max_length=160)
    application: TermNormalizationApplicationRequest | None = None

    @field_validator("field_path", "applicability", "reason", "actor")
    @classmethod
    def trim_strings(cls, value: str) -> str:
        return value.strip()


class TermDecisionRead(BaseModel):
    id: UUID | None
    field_path: str
    raw_value: str | None
    source_status: str
    evidence_status: Literal["checked", "review_required"]
    action: str | None
    scope: str | None
    applicability: str | None
    application: TermNormalizationApplicationRequest | None
    reason: str | None
    actor: str | None
    created_at: str | None


class CommercialTermsRead(BaseModel):
    source_run_id: UUID
    terms: list[TermDecisionRead]


def _observations(extraction: DocumentExtraction) -> dict[str, Fact]:
    output: dict[str, Fact] = {}
    if extraction.commercial_terms:
        for name, fact in extraction.commercial_terms.model_dump().items():
            if fact is not None:
                output[f"commercial_terms.{name}"] = Fact.model_validate(fact)
    for index, discount in enumerate(extraction.discounts):
        values = discount.model_dump()
        for name, fact in values.items():
            if isinstance(fact, dict) and "status" in fact:
                output[f"discounts.{index}.{name}"] = Fact.model_validate(fact)
    for index, line in enumerate(extraction.lines):
        for name in ("item_discount", "conditions", "freight", "taxes", "validity", "lead_time", "minimum_order_quantity"):
            fact = getattr(line, name, None)
            if fact is not None:
                output[f"lines.{index}.{name}"] = fact
    return output


def _checked_paths(source_run) -> set[str]:
    try:
        rows = json.loads(source_run.evidence_json or "[]")
    except (TypeError, ValueError):
        return set()
    return {row.get("field_path") for row in rows if isinstance(row, dict) and row.get("validation_status") == "checked"}


def _read(session: Session, source_run, extraction: DocumentExtraction) -> CommercialTermsRead:
    observations = _observations(extraction)
    decisions = session.exec(select(QuoteTermReviewDecision).where(
        QuoteTermReviewDecision.source_run_id == source_run.run_id
    ).order_by(QuoteTermReviewDecision.created_at.desc(), QuoteTermReviewDecision.id.desc())).all()
    latest = {}
    for row in decisions:
        latest.setdefault(row.field_path, row)
    decision_ids = [row.id for row in latest.values()]
    applications = session.exec(select(QuoteTermNormalizationApplication).where(
        QuoteTermNormalizationApplication.decision_id.in_(decision_ids)
    )).all() if decision_ids else []
    application_by_decision = {row.decision_id: DiscountApplicationRequest(
        operation=row.operation, rate_percent=row.rate_percent
    ) for row in applications}
    moq_applications = session.exec(select(QuoteLineMoqApplication).where(
        QuoteLineMoqApplication.decision_id.in_(decision_ids)
    )).all() if decision_ids else []
    application_by_decision.update({row.decision_id: MoqApplicationRequest(
        operation="line_minimum_order_quantity", quantity=row.quantity, uom=row.uom
    ) for row in moq_applications})
    freight_applications = session.exec(select(QuoteLineFreightApplication).where(
        QuoteLineFreightApplication.decision_id.in_(decision_ids)
    )).all() if decision_ids else []
    application_by_decision.update({row.decision_id: FreightApplicationRequest(
        operation="line_freight_per_unit", amount=row.amount, currency=row.currency, uom=row.uom
    ) for row in freight_applications})
    checked = _checked_paths(source_run)
    values = []
    for path, fact in observations.items():
        decision = latest.get(path)
        evidence = "checked" if path in checked else "review_required"
        values.append(TermDecisionRead(id=decision.id if decision else None, field_path=path,
            raw_value=fact.raw_value, source_status=fact.status, evidence_status=evidence,
            action=decision.action if decision else None, scope=decision.scope if decision else None,
            application=application_by_decision.get(decision.id) if decision else None,
            applicability=decision.applicability if decision else None, reason=decision.reason if decision else None,
            actor=decision.actor if decision else None, created_at=decision.created_at.isoformat() if decision else None))
    return CommercialTermsRead(source_run_id=source_run.run_id, terms=values)


@router.get("/{source_run_id}", response_model=CommercialTermsRead)
def get_terms(event_id: UUID, response_id: UUID, source_run_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        _, _, source, extraction, _ = _scope(session, event_id, response_id, source_run_id)
        return _read(session, source, extraction)


@router.post("/{source_run_id}/decisions", response_model=CommercialTermsRead)
def decide_term(event_id: UUID, response_id: UUID, source_run_id: UUID, payload: TermDecisionRequest, request: Request):
    if len(payload.reason.strip()) < 5:
        raise HTTPException(422, "Provide a meaningful reason for the commercial-term decision.")
    if payload.action == "accept" and (len(payload.applicability.strip()) < 5 or payload.scope == "unknown"):
        raise HTTPException(422, "To accept a term, specify its scope and how it applies.")
    with Session(request.app.state.engine) as session:
        _, _, source, extraction, _ = _scope(session, event_id, response_id, source_run_id)
        fact = _observations(extraction).get(payload.field_path)
        if fact is None:
            raise HTTPException(404, "The requested commercial-term observation was not found in this extraction.")
        if payload.action == "accept":
            if fact.status != "stated" or not fact.raw_value:
                raise HTTPException(409, "Only an explicitly stated, non-conflicting source term can be accepted. Resolve or defer this observation.")
            if payload.field_path not in _checked_paths(source):
                raise HTTPException(409, "The source evidence for this term requires review before acceptance.")
        if payload.application is not None:
            match = re.fullmatch(r"lines\.(\d+)\.(item_discount|minimum_order_quantity|freight)", payload.field_path)
            if payload.action != "accept" or match is None or payload.scope != "line":
                raise HTTPException(422, "A calculation application is supported only for an accepted line-scoped discount, MOQ, or per-unit freight.")
            line_index = int(match.group(1))
            if line_index >= len(extraction.lines):
                raise HTTPException(404, "The quoted line for this discount was not found.")
            if isinstance(payload.application, DiscountApplicationRequest):
                if match.group(2) != "item_discount":
                    raise HTTPException(422, "Discount calculations must refer to an item discount.")
                numbers = re.findall(r"(?<![\w.])([0-9]+(?:\.[0-9]+)?)\s*%", fact.raw_value or "")
                all_numbers = re.findall(r"[0-9]+(?:\.[0-9]+)?", fact.raw_value or "")
                conditions = extraction.lines[line_index].conditions
                conditions_clear = conditions is not None and conditions.status in {"not_stated", "not_applicable"}
                if (len(numbers) != 1 or len(all_numbers) != 1
                        or Decimal(numbers[0]) != payload.application.rate_percent
                        or not conditions_clear):
                    raise HTTPException(422, "Only one unconditional percentage explicitly stated on the line can be applied. Conditional or compound discounts remain excluded for review.")
            elif isinstance(payload.application, MoqApplicationRequest):
                if match.group(2) != "minimum_order_quantity":
                    raise HTTPException(422, "MOQ applications must refer to a minimum-order-quantity observation.")
                raw = fact.raw_value or ""
                numbers = re.findall(r"(?<![\w.])((?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?)", raw)
                unit_match = re.search(r"\b(pcs?|pieces?|cartons?|finished\s+cartons?|boxes?)\b", raw, re.I)
                if len(numbers) != 1 or Decimal(numbers[0].replace(",", "")) != payload.application.quantity or not unit_match:
                    raise HTTPException(422, "MOQ must be one explicit source quantity with a stated unit; ranges or missing units require review.")
                mapping = session.exec(select(QuoteLineMapping).where(
                    QuoteLineMapping.source_run_id == source_run_id,
                    QuoteLineMapping.line_index == line_index)).first()
                buyer_line = session.get(RFxLine, mapping.confirmed_rfx_line_id) if mapping and mapping.status == "buyer_confirmed" and mapping.confirmed_rfx_line_id else None
                aliases = {"pc": "piece", "pcs": "piece", "piece": "piece", "pieces": "piece",
                           "carton": "carton", "cartons": "carton", "finished carton": "carton",
                           "finished cartons": "carton", "finished_carton": "carton", "finished_cartons": "carton",
                           "box": "box", "boxes": "box"}
                source_uom = aliases.get(" ".join(unit_match.group(1).lower().split()))
                requested_uom = aliases.get((buyer_line.requested_uom or "").lower()) if buyer_line else None
                if buyer_line is None or source_uom is None or source_uom != requested_uom or payload.application.uom != buyer_line.requested_uom:
                    raise HTTPException(422, "Confirm the SKU mapping and use the exact buyer-line unit before applying this MOQ.")
            else:
                if match.group(2) != "freight":
                    raise HTTPException(422, "Freight calculations must refer to a line-level freight observation.")
                raw = fact.raw_value or ""
                numbers = re.findall(r"(?<![\w.])((?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?)", raw)
                currency_match = re.search(r"\b(INR|USD|EUR|GBP)\b|₹|\$|€|£", raw, re.I)
                unit_match = re.search(r"(?:/|\bper\s+)(finished\s+cartons?|cartons?|boxes?|pieces?|pcs?|units?)\b", raw, re.I)
                aliases = {"pc": "piece", "pcs": "piece", "piece": "piece", "pieces": "piece",
                           "carton": "carton", "cartons": "carton", "finished carton": "carton",
                           "finished cartons": "carton", "finished_carton": "carton", "finished_cartons": "carton",
                           "box": "box", "boxes": "box", "unit": "unit", "units": "unit"}
                currency_aliases = {"inr": "INR", "₹": "INR", "usd": "USD", "$": "USD",
                                    "eur": "EUR", "€": "EUR", "gbp": "GBP", "£": "GBP"}
                mapping = session.exec(select(QuoteLineMapping).where(
                    QuoteLineMapping.source_run_id == source_run_id,
                    QuoteLineMapping.line_index == line_index)).first()
                buyer_line = session.get(RFxLine, mapping.confirmed_rfx_line_id) if mapping and mapping.status == "buyer_confirmed" and mapping.confirmed_rfx_line_id else None
                source_currency = currency_aliases.get(currency_match.group(0).lower()) if currency_match else None
                source_uom = aliases.get(" ".join(unit_match.group(1).lower().split())) if unit_match else None
                if (len(numbers) != 1 or Decimal(numbers[0].replace(",", "")) != payload.application.amount
                        or source_currency is None or source_currency != payload.application.currency
                        or source_uom is None or buyer_line is None
                        or source_uom != aliases.get((buyer_line.requested_uom or "").lower())
                        or payload.application.uom != buyer_line.requested_uom):
                    raise HTTPException(422, "Only a single explicit freight amount with currency and a per-unit basis matching a buyer-confirmed SKU can be applied.")
        decision = QuoteTermReviewDecision(source_run_id=source_run_id, field_path=payload.field_path,
            action=payload.action, scope=payload.scope, applicability=payload.applicability.strip(),
            reason=payload.reason.strip(), actor=payload.actor.strip())
        session.add(decision); session.flush()
        if isinstance(payload.application, DiscountApplicationRequest):
            session.add(QuoteTermNormalizationApplication(decision_id=decision.id,
                operation=payload.application.operation, rate_percent=payload.application.rate_percent))
        elif isinstance(payload.application, MoqApplicationRequest):
            session.add(QuoteLineMoqApplication(decision_id=decision.id,
                quantity=payload.application.quantity, uom=payload.application.uom))
        elif isinstance(payload.application, FreightApplicationRequest):
            session.add(QuoteLineFreightApplication(decision_id=decision.id,
                amount=payload.application.amount, currency=payload.application.currency,
                uom=payload.application.uom))
        session.add(AuditEvent(event_id=event_id, entity_type="commercial_term_decision", entity_id=decision.id,
            action={"accept": "commercial_term_accepted", "reject": "commercial_term_rejected", "defer": "commercial_term_deferred"}[payload.action],
            actor=payload.actor.strip(), after_json=json.dumps({"source_run_id": str(source_run_id), "field_path": payload.field_path,
                "scope": payload.scope,
                "application": (payload.application.model_dump(mode="json") if payload.application else None)}),
            reason=payload.reason.strip()))
        session.commit()
        return _read(session, source, extraction)
