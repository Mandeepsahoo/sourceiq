import json
import pytest

from sqlmodel import Session, select

from app.extraction_schema import DocumentExtraction, Fact, QuestionnaireAnswer
from app.models import (AuditEvent, ExtractionSourceRun, QuestionnaireQuestion,
                        Submission, SupplierAnswerDecision, SupplierQualificationSnapshot)
from test_distribution import API, setup as distribution_setup
from test_sku_mapping_api import prepared_source


@pytest.fixture
def setup(tmp_path):
    yield from distribution_setup.__wrapped__(tmp_path)


def add_questionnaire_answer(app, response_id, run_id, evidence_checked=True):
    with Session(app.state.engine) as session:
        submission = session.get(Submission, response_id)
        question = QuestionnaireQuestion(version_id=submission.version_id, question_code="ISO9001",
            prompt="Do you hold current ISO 9001 certification?", answer_type="yes_no",
            mandatory=True, evidence_required=True, evaluation_rule="Current certificate required", display_order=1)
        session.add(question)
        source = session.get(ExtractionSourceRun, run_id)
        extraction = DocumentExtraction.model_validate_json(source.extraction_json)
        extraction.questionnaire_answers = [QuestionnaireAnswer(
            question_reference=Fact(status="stated", raw_value="ISO9001", citations=[]),
            original_answer=Fact(status="stated", raw_value="Yes", citations=[]),
            structured_answer="yes", answer_status="stated",
            documentary_evidence=Fact(status="stated", raw_value="Certificate ref A-1", citations=[]),
            candidate_buyer_question_code="ISO9001", mapping_status="exact_id")]
        source.extraction_json = extraction.model_dump_json()
        rows = [{"field_path": "questionnaire_answers.0.documentary_evidence", "validation_status": "checked"}] if evidence_checked else []
        source.evidence_json = json.dumps(rows)
        session.commit()
        return question.id


def test_buyer_qualification_requires_checked_evidence_and_persists_history(setup):
    app, client, event_id, response_id, run_id, _ = prepared_source(setup)
    question_id = add_questionnaire_answer(app, response_id, run_id)
    base = f"{API}/events/{event_id}/responses/{response_id}/qualification/{run_id}"
    workspace = client.get(base)
    assert workspace.status_code == 200, workspace.text
    assert workspace.json()["status"] == "pending"
    assert workspace.json()["answers"][0]["suggested_question_code"] == "ISO9001"
    passed = client.post(base + "/answers/0", json={"question_code": "ISO9001", "outcome": "pass",
        "reason": "Reviewed the checked certificate evidence and expiry date."})
    assert passed.status_code == 200, passed.text
    # Other published mandatory criteria are still unanswered, so vendor-level qualification stays pending.
    assert passed.json()["status"] == "pending"
    assert next(row for row in passed.json()["criteria"] if row["question_code"] == "ISO9001")["outcome"] == "pass"
    failed = client.post(base + "/answers/0", json={"question_code": "ISO9001", "outcome": "fail",
        "reason": "The submitted certificate is expired."})
    assert failed.status_code == 200, failed.text
    assert failed.json()["status"] == "fail"
    with Session(app.state.engine) as session:
        decisions = session.exec(select(SupplierAnswerDecision).where(
            SupplierAnswerDecision.source_run_id == run_id)).all()
        snapshots = session.exec(select(SupplierQualificationSnapshot).where(
            SupplierQualificationSnapshot.source_run_id == run_id)).all()
        assert len(decisions) == len(snapshots) == 2
        assert session.get(QuestionnaireQuestion, question_id) is not None
        assert len(session.exec(select(AuditEvent).where(AuditEvent.action == "buyer_qualification_answer_reviewed")).all()) == 2


def test_mandatory_pass_without_checked_evidence_is_rejected(setup):
    app, client, event_id, response_id, run_id, _ = prepared_source(setup)
    add_questionnaire_answer(app, response_id, run_id, evidence_checked=False)
    url = f"{API}/events/{event_id}/responses/{response_id}/qualification/{run_id}/answers/0"
    response = client.post(url, json={"question_code": "ISO9001", "outcome": "pass",
        "reason": "Supplier stated that certification is current."})
    assert response.status_code == 422
    assert "checked documentary evidence" in response.json()["error"]["message"]
