"""Buyer decision based qualification; extracted supplier answers are not decisions."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class QualificationCriterion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: UUID
    question_code: str
    mandatory: bool
    evidence_required: bool
    outcome: Literal["pass", "fail", "pending"] | None
    reason: str


class QualificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["pass", "fail", "pending", "not_required"]
    rule_version: str = "buyer-reviewed-questionnaire-1.0"
    criteria: list[QualificationCriterion]


def evaluate_qualification(questions: list, decisions: list) -> QualificationResult:
    """Evaluate only buyer-reviewed decisions; unanswered mandatory criteria stay pending."""
    by_question: dict[UUID, list] = {}
    latest_by_answer: dict[int, object] = {}
    for decision in sorted(decisions, key=lambda item: (item.created_at, str(item.id))):
        latest_by_answer[decision.answer_index] = decision
    for decision in latest_by_answer.values():
        by_question.setdefault(decision.question_id, []).append(decision)
    criteria: list[QualificationCriterion] = []
    for question in sorted((q for q in questions if q.mandatory), key=lambda q: q.display_order):
        rows = by_question.get(question.id, [])
        if not rows:
            outcome, reason = None, "No buyer-reviewed supplier answer is recorded."
        elif len(rows) > 1:
            outcome, reason = "pending", "Multiple supplier answers map to this criterion and require reconciliation."
        else:
            outcome = rows[0].outcome
            reason = rows[0].reason
        criteria.append(QualificationCriterion(question_id=question.id, question_code=question.question_code,
            mandatory=True, evidence_required=question.evidence_required, outcome=outcome, reason=reason))
    if not criteria:
        status = "not_required"
    elif any(item.outcome == "fail" for item in criteria):
        status = "fail"
    elif any(item.outcome != "pass" for item in criteria):
        status = "pending"
    else:
        status = "pass"
    return QualificationResult(status=status, criteria=criteria)
