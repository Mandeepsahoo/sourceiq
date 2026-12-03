"""Evidence-gated buyer review of supplier coverage for published delivery locations."""
import json
import re
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import Session, select

from app.models import AuditEvent, SupplierDeliveryCoverageDecision
from app.rfx_versions import procurement_basis
from app.sku_mapping_api import _scope


router = APIRouter(prefix="/api/distribution/events/{event_id}/responses/{response_id}/delivery-coverage",
                   tags=["supplier-delivery-coverage"])
FIELD_PATH = "commercial_terms.delivery_locations"


class CoverageDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: str = Field(pattern="^(covered|not_covered|defer)$")
    reason: str = Field(min_length=5, max_length=1000)
    actor: str = Field(default="Category Buyer", min_length=1, max_length=160)

    @field_validator("reason", "actor")
    @classmethod
    def trim_and_require(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 1:
            raise ValueError("A review value must not be blank.")
        return normalized


class CoverageLocationRead(BaseModel):
    location: str
    percentage: str
    raw_source_value: str | None
    evidence_status: str
    outcome: str
    decision_id: UUID | None
    source_run_id: UUID
    reason: str | None


class CoverageWorkspaceRead(BaseModel):
    submission_id: UUID
    source_run_id: UUID
    locations: list[CoverageLocationRead]


def _checked_paths(source) -> set[str]:
    try:
        records = json.loads(source.evidence_json or "[]")
    except (TypeError, ValueError):
        return set()
    return {row.get("field_path") for row in records if isinstance(row, dict)
            and row.get("validation_status") == "checked"}


def _workspace(session: Session, submission, source, version):
    try:
        basis = procurement_basis(version)
    except (TypeError, ValueError) as error:
        raise HTTPException(409, "Published delivery locations are invalid; supplier coverage cannot be reviewed.") from error
    if not basis or not basis.allocations:
        return CoverageWorkspaceRead(submission_id=submission.id, source_run_id=source.run_id, locations=[])
    fact = None
    if source.extraction_json:
        try:
            extraction = json.loads(source.extraction_json)
            fact = (extraction.get("commercial_terms") or {}).get("delivery_locations")
        except (TypeError, ValueError):
            pass
    raw = fact.get("raw_value") if isinstance(fact, dict) and fact.get("status") == "stated" else None
    checked = FIELD_PATH in _checked_paths(source)
    decisions = session.exec(select(SupplierDeliveryCoverageDecision).where(
        SupplierDeliveryCoverageDecision.submission_id == submission.id,
        SupplierDeliveryCoverageDecision.source_run_id == source.run_id,
        SupplierDeliveryCoverageDecision.location.in_([row.location for row in basis.allocations]),
    ).order_by(SupplierDeliveryCoverageDecision.created_at.desc(),
               SupplierDeliveryCoverageDecision.id.desc())).all()
    latest = {}
    for decision in decisions:
        latest.setdefault(decision.location.casefold(), decision)
    locations = []
    for allocation in basis.allocations:
        decision = latest.get(allocation.location.casefold())
        current_raw = decision.raw_source_value if decision else raw
        outcome = decision.outcome if decision else "review_required"
        if outcome == "defer":
            outcome = "review_required"
        locations.append(CoverageLocationRead(location=allocation.location, percentage=str(allocation.percent),
            raw_source_value=current_raw, evidence_status="checked" if checked and current_raw else "review_required",
            outcome=outcome, decision_id=decision.id if decision else None, source_run_id=source.run_id,
            reason=decision.reason if decision else None))
    return CoverageWorkspaceRead(submission_id=submission.id, source_run_id=source.run_id, locations=locations)


@router.get("/{source_run_id}", response_model=CoverageWorkspaceRead)
def get_coverage(event_id: UUID, response_id: UUID, source_run_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        submission, version, source, _, _ = _scope(session, event_id, response_id, source_run_id)
        return _workspace(session, submission, source, version)


@router.post("/{source_run_id}/{location_index}", response_model=CoverageWorkspaceRead)
def decide_coverage(event_id: UUID, response_id: UUID, source_run_id: UUID, location_index: int,
                    payload: CoverageDecisionRequest, request: Request):
    with Session(request.app.state.engine) as session:
        submission, version, source, extraction, _ = _scope(session, event_id, response_id, source_run_id)
        try:
            basis = procurement_basis(version)
        except (TypeError, ValueError) as error:
            raise HTTPException(409, "Published delivery locations are invalid; supplier coverage cannot be reviewed.") from error
        if not basis or location_index < 0 or location_index >= len(basis.allocations):
            raise HTTPException(404, "Delivery location not found in this published RFx version.")
        location = basis.allocations[location_index].location
        fact = extraction.commercial_terms.delivery_locations if extraction.commercial_terms else None
        raw = fact.raw_value if fact and fact.status == "stated" else None
        if payload.outcome != "defer":
            if not raw or fact.status != "stated":
                raise HTTPException(409, "Coverage requires a stated supplier delivery-location response; missing or conflicting values remain unresolved.")
            if FIELD_PATH not in _checked_paths(source):
                raise HTTPException(409, "The supplier location evidence must be checked before it can support a coverage decision.")
            normalized_raw = " ".join(raw.casefold().split())
            normalized_location = " ".join(location.casefold().split())
            position = normalized_raw.find(normalized_location)
            if position < 0:
                raise HTTPException(422, "The checked supplier wording does not identify this RFx delivery location; keep it unresolved or request supplier clarification.")
            context = next((segment for segment in re.split(r"\b(?:but|however|although|except)\b|[;.!?]", normalized_raw)
                            if normalized_location in segment), normalized_raw)
            negative = re.search(r"\b(?:not|no|cannot|can't|unable|exclude\w*|outside|don't|do not)\b", context)
            if payload.outcome == "covered" and negative:
                raise HTTPException(422, "The nearby source wording may qualify or exclude this location; resolve its meaning before confirming coverage.")
            if payload.outcome == "not_covered" and not negative:
                raise HTTPException(422, "The source wording does not explicitly indicate non-coverage near this location; defer or review the supplier response.")
        row = SupplierDeliveryCoverageDecision(submission_id=submission.id, source_run_id=source_run_id,
            location=location, outcome=payload.outcome, raw_source_value=raw or "",
            evidence_json=json.dumps({"field_path": FIELD_PATH, "source_run_id": str(source_run_id),
                "evidence_status": "checked" if raw and FIELD_PATH in _checked_paths(source) else "review_required"}),
            reason=payload.reason.strip(), actor=payload.actor.strip())
        session.add(row)
        session.flush()
        session.add(AuditEvent(event_id=event_id, entity_type="supplier_delivery_coverage", entity_id=row.id,
            action="supplier_delivery_coverage_reviewed", actor=row.actor,
            after_json=json.dumps({"submission_id": str(submission.id), "source_run_id": str(source_run_id),
                "location": location, "outcome": row.outcome, "raw_source_value": raw}),
            reason=row.reason))
        session.commit()
        return _workspace(session, submission, source, version)
