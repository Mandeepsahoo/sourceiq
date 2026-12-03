"""Source-scoped buyer corrections for extracted quote fields."""

import json
import re
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import Session, select

from app.models import AuditEvent, QuoteFieldCorrection, utc_now
from app.sku_mapping_api import _scope


router = APIRouter(prefix="/api/distribution/events/{event_id}/responses/{response_id}/quote-review",
                   tags=["quote-review"])
EDITABLE_FIELDS = {"quoted_price", "original_currency", "pricing_basis"}


class CorrectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_index: int = Field(ge=0)
    field_name: str
    corrected_value: str = Field(min_length=1, max_length=1000)
    reason: str = Field(min_length=5, max_length=1000)

    @field_validator("field_name")
    @classmethod
    def allow_reviewable_fields(cls, value: str) -> str:
        if value not in EDITABLE_FIELDS:
            raise ValueError("Only quoted price, currency, and pricing basis can be corrected in this workflow.")
        return value

    @field_validator("corrected_value", "reason")
    @classmethod
    def require_nonblank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("A correction value and reason cannot be blank.")
        return normalized

    @field_validator("corrected_value")
    @classmethod
    def validate_currency_format(cls, value: str, info):
        if info.data.get("field_name") == "original_currency" and not re.fullmatch(r"[A-Za-z]{3}", value):
            raise ValueError("Enter a three-letter ISO currency code, such as INR or USD.")
        return value


class CorrectionRead(BaseModel):
    id: UUID
    source_run_id: UUID
    line_index: int
    field_name: str
    original_value: str | None
    prior_corrected_value: str | None
    corrected_value: str
    reason: str
    actor: str
    created_at: str


def _read(row: QuoteFieldCorrection) -> CorrectionRead:
    return CorrectionRead(id=row.id, source_run_id=row.source_run_id, line_index=row.line_index,
        field_name=row.field_name, original_value=row.original_value,
        prior_corrected_value=row.prior_corrected_value, corrected_value=row.corrected_value,
        reason=row.reason, actor=row.actor, created_at=row.created_at.isoformat())


@router.get("/{source_run_id}/corrections", response_model=list[CorrectionRead])
def list_corrections(event_id: UUID, response_id: UUID, source_run_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        _scope(session, event_id, response_id, source_run_id)
        rows = session.exec(select(QuoteFieldCorrection).where(
            QuoteFieldCorrection.source_run_id == source_run_id
        ).order_by(QuoteFieldCorrection.created_at, QuoteFieldCorrection.id)).all()
        return [_read(row) for row in rows]


@router.post("/{source_run_id}/corrections", response_model=CorrectionRead)
def correct_field(event_id: UUID, response_id: UUID, source_run_id: UUID,
                  payload: CorrectionRequest, request: Request):
    with Session(request.app.state.engine) as session:
        _, _, source, extraction, _ = _scope(session, event_id, response_id, source_run_id)
        if payload.line_index >= len(extraction.lines):
            raise HTTPException(404, "The extracted quote line was not found.")
        if payload.field_name == "original_currency" and not re.fullmatch(r"[A-Za-z]{3}", payload.corrected_value):
            raise HTTPException(422, "Enter a three-letter ISO currency code, such as INR or USD.")
        line = extraction.lines[payload.line_index]
        raw_fact = {"quoted_price": line.quoted_price, "original_currency": line.original_currency}.get(payload.field_name)
        raw_original = raw_fact.raw_value if raw_fact and raw_fact.status == "stated" else None
        previous = session.exec(select(QuoteFieldCorrection).where(
            QuoteFieldCorrection.source_run_id == source_run_id,
            QuoteFieldCorrection.line_index == payload.line_index,
            QuoteFieldCorrection.field_name == payload.field_name,
        ).order_by(QuoteFieldCorrection.created_at.desc(), QuoteFieldCorrection.id.desc())).first()
        row = QuoteFieldCorrection(source_run_id=source_run_id, line_index=payload.line_index,
            field_name=payload.field_name, original_value=raw_original,
            prior_corrected_value=previous.corrected_value if previous else None,
            corrected_value=payload.corrected_value, reason=payload.reason)
        session.add(row)
        session.flush()
        session.add(AuditEvent(event_id=event_id, entity_type="quote_field_correction", entity_id=row.id,
            action="buyer_quote_field_corrected", actor="Category Buyer",
            before_json=json.dumps({"original_value": raw_original, "prior_corrected_value": previous.corrected_value if previous else None}),
            after_json=json.dumps({"corrected_value": row.corrected_value, "field_name": row.field_name,
                                   "source_run_id": str(source_run_id), "line_index": row.line_index}),
            reason=row.reason))
        session.commit()
        session.refresh(row)
        return _read(row)
