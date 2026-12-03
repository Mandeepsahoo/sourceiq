from types import SimpleNamespace
from uuid import uuid4

from app.qualification import evaluate_qualification


def q(code, mandatory=True, evidence=False, order=0):
    return SimpleNamespace(id=uuid4(), question_code=code, mandatory=mandatory,
        evidence_required=evidence, display_order=order)


def d(answer_index, question_id, outcome, created_at, reason="Reviewed answer"):
    return SimpleNamespace(answer_index=answer_index, question_id=question_id,
        outcome=outcome, created_at=created_at, id=uuid4(), reason=reason)


def test_mandatory_missing_answer_is_pending_and_optional_does_not_block():
    mandatory, optional = q("ISO", evidence=True), q("CAP", mandatory=False)
    result = evaluate_qualification([mandatory, optional], [])
    assert result.status == "pending"
    assert len(result.criteria) == 1
    assert result.criteria[0].outcome is None


def test_all_mandatory_buyer_passes_are_required_for_pass():
    first, second = q("ISO", order=1), q("QUALITY", order=2)
    result = evaluate_qualification([first, second], [d(0, first.id, "pass", 1)])
    assert result.status == "pending"
    result = evaluate_qualification([first, second], [d(0, first.id, "pass", 1), d(1, second.id, "pass", 2)])
    assert result.status == "pass"


def test_buyer_fail_excludes_vendor_and_later_same_answer_decision_supersedes():
    criterion = q("ISO")
    result = evaluate_qualification([criterion], [d(0, criterion.id, "fail", 1)])
    assert result.status == "fail"
    result = evaluate_qualification([criterion], [d(0, criterion.id, "fail", 1), d(0, criterion.id, "pass", 2)])
    assert result.status == "pass"


def test_multiple_answer_rows_for_one_mandatory_criterion_remain_pending():
    criterion = q("ISO")
    result = evaluate_qualification([criterion], [d(0, criterion.id, "pass", 1), d(1, criterion.id, "pass", 2)])
    assert result.status == "pending"


def test_qualification_requires_every_mandatory_criterion():
    first, second = q("ISO", evidence=True, order=1), q("QUALITY", evidence=True, order=2)
    result = evaluate_qualification([first, second], [d(0, first.id, "pass", 1)])
    assert result.status == "pending"
