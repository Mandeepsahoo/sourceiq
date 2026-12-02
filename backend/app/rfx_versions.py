import json
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.models import AuditEvent, QuestionnaireQuestion, RFxConversation, RFxLine, RFxVersion, SourcingEvent
from app.rfx_rules import DeliveryAllocation, ProcurementBasis, protected_fields, quantity_schedule


DEMO_SEED_KEY = "corrugated-annual-demo-v1"


class IssuedVersion(BaseModel):
    id: UUID
    version_number: int
    title: str
    status: str
    published_at: datetime
    response_deadline: datetime | None
    predecessor_id: UUID | None
    revision_reason: str | None


class IssuedLine(BaseModel):
    id: UUID
    line_code: str
    description: str
    specifications: str
    quantity: Decimal | None
    uom: str
    delivery_requirement: str
    conversion_weight_kg: Decimal | None


class IssuedQuestion(BaseModel):
    question_code: str
    prompt: str
    answer_type: str
    mandatory: bool
    evidence_required: bool
    evaluation_rule: str


class IssuedQuantity(BaseModel):
    unit: str
    quotation_quantity: Decimal
    estimated_contract_quantity: Decimal | None


class IssuedQuantityBasis(BaseModel):
    quantity_period: str
    contract_months: int | None
    quantities_are_estimates: bool
    allocations: list[DeliveryAllocation]
    totals: list[IssuedQuantity]


class IssuedRequirements(IssuedVersion):
    event_id: UUID
    objective: str
    category: str
    delivery_location: str
    delivery_date: date | None
    base_currency: str
    commercial_basis: str
    commercial_terms: str
    lines: list[IssuedLine]
    questionnaire: list[IssuedQuestion]
    quantity_basis: IssuedQuantityBasis | None = None


def procurement_basis(version: RFxVersion) -> ProcurementBasis | None:
    return ProcurementBasis.model_validate_json(version.procurement_basis_json) if version.procurement_basis_json else None


def supplier_text_fields(title, objective, location, terms, lines, questions):
    yield from (("RFx title", title), ("Sourcing objective", objective), ("Delivery location", location), ("Supplier commercial terms", terms))
    for code, description, specifications, delivery in lines:
        yield f"Line {code}", "\n".join(value for value in (code, description, specifications, delivery) if value)
    for code, prompt, rule in questions:
        yield f"Question {code}", "\n".join(value for value in (code, prompt, rule) if value)


def disclosure_blockers(requirements: IssuedRequirements) -> list[str]:
    fields = supplier_text_fields(requirements.title, requirements.objective, requirements.delivery_location, requirements.commercial_terms,
        ((line.line_code, line.description, line.specifications, line.delivery_requirement) for line in requirements.lines),
        ((question.question_code, question.prompt, question.evaluation_rule) for question in requirements.questionnaire))
    allocation_fields = (("Delivery allocation", item.location) for item in requirements.quantity_basis.allocations) if requirements.quantity_basis else ()
    return protected_fields((*fields, *allocation_fields))


def require_safe_supplier_release(requirements: IssuedRequirements) -> None:
    if fields := disclosure_blockers(requirements):
        raise HTTPException(409, "Supplier release is blocked by buyer-only information in " + ", ".join(fields) + ". Move that information to Buyer-only notes in a revised RFx.")


def specification_text(line: RFxLine) -> str:
    specifications = json.loads(line.specifications_json or "{}")
    if "requirements_text" in specifications:
        return specifications["requirements_text"] or ""
    return "\n".join(f"{name}: {value}" for name, value in sorted(specifications.items()) if name != "source_reference")


def issued_version(session: Session, event_id: UUID, version_id: UUID) -> RFxVersion:
    version = session.get(RFxVersion, version_id)
    if version is None or version.event_id != event_id or version.published_at is None or version.snapshot_title is None:
        raise HTTPException(404, "Published RFx version not found for this event.")
    return version


def version_summary(version: RFxVersion) -> IssuedVersion:
    return IssuedVersion(
        id=version.id, version_number=version.version_number, title=version.snapshot_title,
        status=version.status, published_at=version.published_at, response_deadline=version.response_deadline,
        predecessor_id=version.supersedes_version_id, revision_reason=version.revision_reason,
    )


def version_lines(session: Session, version_id: UUID) -> list[RFxLine]:
    return list(session.exec(select(RFxLine).where(RFxLine.version_id == version_id).order_by(RFxLine.line_code)))


def version_questions(session: Session, version_id: UUID) -> list[QuestionnaireQuestion]:
    return list(session.exec(select(QuestionnaireQuestion).where(QuestionnaireQuestion.version_id == version_id)
                             .order_by(QuestionnaireQuestion.display_order, QuestionnaireQuestion.question_code)))


def issued_requirements(session: Session, version: RFxVersion) -> IssuedRequirements:
    lines = version_lines(session, version.id)
    basis = procurement_basis(version)
    return IssuedRequirements(
        **version_summary(version).model_dump(), event_id=version.event_id,
        objective=version.snapshot_objective or "", category=version.snapshot_category or "",
        delivery_location=version.delivery_location, delivery_date=version.delivery_date,
        base_currency=version.base_currency, commercial_basis=version.commercial_basis, commercial_terms=version.commercial_terms,
        lines=[IssuedLine(id=line.id, line_code=line.line_code, description=line.description,
                          specifications=specification_text(line), quantity=line.requested_quantity,
                          uom=line.requested_uom, delivery_requirement=line.delivery_requirement,
                          conversion_weight_kg=line.conversion_weight_kg)
               for line in lines],
        questionnaire=[IssuedQuestion.model_validate(question, from_attributes=True)
                       for question in version_questions(session, version.id)],
        quantity_basis=quantity_schedule(basis, ((line.requested_uom, line.requested_quantity) for line in lines)) if basis else None,
    )


def copy_version_content(session: Session, source_id: UUID, target_id: UUID) -> None:
    excluded = {"id", "version_id"}
    for line in version_lines(session, source_id):
        session.add(RFxLine(version_id=target_id, **line.model_dump(exclude=excluded)))
    for question in version_questions(session, source_id):
        session.add(QuestionnaireQuestion(version_id=target_id, **question.model_dump(exclude=excluded)))


def latest_conversation(session: Session, event_id: UUID) -> RFxConversation | None:
    return session.exec(select(RFxConversation).where(RFxConversation.event_id == event_id)
                        .order_by(RFxConversation.created_at.desc(), RFxConversation.id.desc())).first()


def record_audit(session: Session, event_id: UUID, kind: str, entity_id: UUID, action: str,
                 *, reason: str | None = None, before: dict | None = None, after: dict | None = None) -> None:
    session.add(AuditEvent(event_id=event_id, entity_type=kind, entity_id=entity_id, action=action,
                           actor="buyer_workspace", reason=reason,
                           before_json=json.dumps(before, default=str) if before is not None else None,
                           after_json=json.dumps(after, default=str) if after is not None else None))


def start_revision(session: Session, event: SourcingEvent, source: RFxVersion, reason: str) -> RFxConversation:
    if source.status != "published":
        raise HTTPException(409, "Start a revision from the latest published RFx version.")
    if session.exec(select(RFxVersion.id).where(RFxVersion.event_id == event.id, RFxVersion.status == "draft")).first():
        raise HTTPException(409, "This RFx already has an editable draft. Open it to continue the revision.")
    latest_number = session.exec(select(RFxVersion.version_number).where(RFxVersion.event_id == event.id)
                                 .order_by(RFxVersion.version_number.desc())).first()
    draft = RFxVersion(
        event_id=event.id, version_number=(latest_number or 0) + 1,
        base_currency=source.base_currency, delivery_location=source.delivery_location,
        delivery_date=source.delivery_date, response_deadline=source.response_deadline,
        commercial_basis=source.commercial_basis, commercial_terms=source.commercial_terms,
        buyer_private_notes=source.buyer_private_notes, procurement_basis_json=source.procurement_basis_json,
        field_provenance_json=source.field_provenance_json, supersedes_version_id=source.id,
        revision_reason=reason,
    )
    session.add(draft)
    session.flush()
    copy_version_content(session, source.id, draft.id)
    event.status = "draft"
    # Keep the last published conversation readable and start a separate revision thread.
    conversation = RFxConversation(event_id=event.id, version_id=draft.id)
    session.add(conversation)
    record_audit(session, event.id, "rfx_version", draft.id, "revision_started", reason=reason, before={"version_id": source.id})
    return conversation
