"""Buyer review API for supplier questionnaire answers and qualification."""

import json
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import Session, select

from app.models import (AuditEvent, QuestionnaireQuestion, SupplierAnswerDecision,
                        SupplierQualificationSnapshot)
from app.qualification import QualificationResult, evaluate_qualification
from app.sku_mapping_api import _scope


router = APIRouter(prefix="/api/distribution/events/{event_id}/responses/{response_id}/qualification",
                   tags=["supplier-qualification"])


class AnswerReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_code: str = Field(min_length=1, max_length=24)
    outcome: str = Field(pattern="^(pass|fail|pending)$")
    reason: str = Field(min_length=5, max_length=1000)

    @field_validator("question_code")
    @classmethod
    def nonblank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("A question code must not be blank.")
        return normalized

    @field_validator("reason")
    @classmethod
    def reason_nonblank(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 5:
            raise ValueError("Enter a reason of at least five non-whitespace characters.")
        return normalized


class AnswerRead(BaseModel):
    answer_index: int
    answer_text: str | None
    question_reference: str | None
    suggested_question_code: str | None
    mapping_status: str
    evidence_checked: bool
    decision: str | None
    decision_reason: str | None


class QualificationWorkspace(BaseModel):
    source_run_id: UUID
    submission_id: UUID
    status: str
    criteria: list[dict]
    questions: list[dict]
    answers: list[AnswerRead]


def _decision_rows(session: Session, source_run_id: UUID):
    return session.exec(select(SupplierAnswerDecision).where(
        SupplierAnswerDecision.source_run_id == source_run_id
    ).order_by(SupplierAnswerDecision.created_at, SupplierAnswerDecision.id)).all()


def _workspace(session: Session, event_id: UUID, response_id: UUID, source_run_id: UUID,
               version, source, extraction):
    questions = session.exec(select(QuestionnaireQuestion).where(
        QuestionnaireQuestion.version_id == version.id
    ).order_by(QuestionnaireQuestion.display_order)).all()
    checked = set()
    try:
        evidence = json.loads(source.evidence_json or "[]")
        checked = {entry.get("field_path") for entry in evidence if isinstance(entry, dict)
                   and entry.get("validation_status") == "checked"}
    except (ValueError, TypeError):
        pass
    decisions = _decision_rows(session, source_run_id)
    latest = {}
    for row in decisions:
        latest[row.answer_index] = row
    answers = []
    for index, answer in enumerate(extraction.questionnaire_answers):
        fact = answer.original_answer
        evidence_path = f"questionnaire_answers.{index}.documentary_evidence"
        decision = latest.get(index)
        answers.append(AnswerRead(answer_index=index,
            answer_text=fact.raw_value if fact and fact.status == "stated" else None,
            question_reference=answer.question_reference.raw_value if answer.question_reference else None,
            suggested_question_code=answer.candidate_buyer_question_code,
            mapping_status=answer.mapping_status,
            evidence_checked=evidence_path in checked,
            decision=decision.outcome if decision else None,
            decision_reason=decision.reason if decision else None))
    result = evaluate_qualification(questions, decisions)
    return QualificationWorkspace(source_run_id=source_run_id, submission_id=response_id,
        status=result.status, criteria=[item.model_dump(mode="json") for item in result.criteria],
        questions=[{"id": str(question.id), "question_code": question.question_code, "prompt": question.prompt,
                    "mandatory": question.mandatory, "evidence_required": question.evidence_required}
                   for question in questions], answers=answers)


@router.get("/{source_run_id}", response_model=QualificationWorkspace)
def get_qualification(event_id: UUID, response_id: UUID, source_run_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        _, version, source, extraction, _ = _scope(session, event_id, response_id, source_run_id)
        return _workspace(session, event_id, response_id, source_run_id, version, source, extraction)


@router.post("/{source_run_id}/answers/{answer_index}", response_model=QualificationWorkspace)
def decide_answer(event_id: UUID, response_id: UUID, source_run_id: UUID, answer_index: int,
                  payload: AnswerReviewRequest, request: Request):
    with Session(request.app.state.engine) as session:
        submission, version, source, extraction, _ = _scope(session, event_id, response_id, source_run_id)
        if answer_index < 0 or answer_index >= len(extraction.questionnaire_answers):
            raise HTTPException(404, "Extracted questionnaire answer not found.")
        question = session.exec(select(QuestionnaireQuestion).where(
            QuestionnaireQuestion.version_id == version.id,
            QuestionnaireQuestion.question_code == payload.question_code,
        )).first()
        if question is None:
            raise HTTPException(422, "Select a questionnaire criterion from this published RFx version.")
        answer = extraction.questionnaire_answers[answer_index]
        answer_fact = answer.original_answer
        if payload.outcome == "pass" and (not answer_fact or answer_fact.status != "stated" or not answer_fact.raw_value):
            raise HTTPException(422, "A pass requires a stated supplier answer; missing or unreadable answers remain pending.")
        if payload.outcome == "pass" and question.evidence_required:
            path = f"questionnaire_answers.{answer_index}.documentary_evidence"
            try:
                evidence = json.loads(source.evidence_json or "[]")
            except (ValueError, TypeError):
                evidence = []
            checked = any(isinstance(item, dict) and item.get("field_path") == path
                          and item.get("validation_status") == "checked" for item in evidence)
            if not answer_fact or answer_fact.status != "stated" or not checked:
                raise HTTPException(422, "A mandatory pass requires a stated answer and checked documentary evidence.")
        row = SupplierAnswerDecision(source_run_id=source_run_id, answer_index=answer_index,
            question_id=question.id, answer_text=answer_fact.raw_value if answer_fact and answer_fact.raw_value else "",
            outcome=payload.outcome, evidence_json=json.dumps({"answer_index": answer_index,
                "field_path": f"questionnaire_answers.{answer_index}.documentary_evidence"}),
            reason=payload.reason.strip())
        session.add(row)
        session.flush()
        session.add(AuditEvent(event_id=event_id, entity_type="supplier_answer_decision", entity_id=row.id,
            action="buyer_qualification_answer_reviewed", actor="Category Buyer",
            after_json=json.dumps({"question_code": question.question_code, "outcome": row.outcome,
                "source_run_id": str(source_run_id), "answer_index": answer_index}), reason=row.reason))
        result = evaluate_qualification(
            session.exec(select(QuestionnaireQuestion).where(QuestionnaireQuestion.version_id == version.id)).all(),
            _decision_rows(session, source_run_id),
        )
        snapshot = SupplierQualificationSnapshot(source_run_id=source_run_id,
            submission_id=submission.id, status=result.status, rule_version=result.rule_version,
            result_json=result.model_dump_json())
        session.add(snapshot)
        session.add(AuditEvent(event_id=event_id, entity_type="supplier_qualification_snapshot", entity_id=snapshot.id,
            action="qualification_recomputed", actor="system", after_json=result.model_dump_json()))
        session.commit()
        return _workspace(session, event_id, response_id, source_run_id, version, source, extraction)
