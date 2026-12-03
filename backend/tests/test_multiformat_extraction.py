from io import BytesIO
from types import SimpleNamespace

from docx import Document
from PIL import Image

from app import document_extraction
from app.config import Settings
from app.document_extraction import (OpenAIExtractionProvider, check_evidence, docx_batches, merge_docx_batches,
                                     parse_source, enforce_source_backed_line_identity, enforce_document_role,
                                     email_quote_row_candidates, _provider_retry_delay)
from app.extraction_jobs import _cross_document_variances
from app.extraction_schema import Fact
from test_extraction import mock_sdk, provider_response, quotation


def make_docx():
    document = Document()
    document.add_paragraph("Aster Vale quotation; valid for 30 days.")
    first = document.add_table(rows=2, cols=2)
    first.cell(0, 0).text = "Supplier code"
    first.cell(0, 1).text = "Quoted price"
    first.cell(1, 0).text = "AV-01"
    first.cell(1, 1).text = "INR 37.80 per carton"
    second = document.add_table(rows=1, cols=1)
    second.cell(0, 0).text = "Payment: Net 45"
    result = BytesIO()
    document.save(result)
    return result.getvalue()


def test_docx_parser_preserves_body_order_and_table_coordinates():
    parsed = parse_source("docx", make_docx(), None)
    assert not parsed.issues
    assert [segment.text for segment in parsed.segments] == [
        "Aster Vale quotation; valid for 30 days.", "Supplier code", "Quoted price", "AV-01",
        "INR 37.80 per carton", "Payment: Net 45",
    ]
    price = parsed.segments[4]
    assert price.location.table == "Table 1 row 2 cell 2"
    result = quotation("37.80", price.id, price.text)
    evidence, issues = check_evidence("docx-source", parsed, result)
    assert evidence[0].validation_status == "checked"
    assert evidence[0].location == price.location and evidence[0].extraction_method == "docx_text"
    assert not issues


def test_docx_batches_keep_table_rows_and_withhold_lines_outside_focus_rows():
    parsed = parse_source("docx", make_docx(), None)
    batches = docx_batches(parsed)
    table_batch = next(batch for batch in batches if batch["table"])
    assert [row["row"] for row in table_batch["focus"]] == [2]
    assert [row["text"] for row in table_batch["context"][0]["cells"]] == ["Supplier code", "Quoted price"]
    price_id = next(segment.id for segment in parsed.segments if segment.text == "INR 37.80 per carton")
    valid = quotation("37.80", price_id, "INR 37.80 per carton")
    merged = merge_docx_batches(parsed, [(table_batch, valid)])
    assert len(merged.lines) == 1
    header_id = next(segment.id for segment in parsed.segments if segment.text == "Quoted price")
    invalid = quotation("37.80", header_id, "Quoted price")
    withheld = merge_docx_batches(parsed, [(table_batch, invalid)])
    assert not withheld.lines and any(issue.code == "invalid_source_reference" for issue in withheld.issues)


def test_image_visual_observation_is_never_claimed_as_checked_text():
    stream = BytesIO()
    Image.new("RGB", (24, 16), "white").save(stream, format="PNG")
    parsed = parse_source("png", stream.getvalue(), None)
    result = quotation("37.80", "IMAGE1", "INR 37.80 per carton")
    evidence, issues = check_evidence("image-source", parsed, result)
    assert evidence[0].validation_status == "unavailable"
    assert evidence[0].location.image_region == (0, 0, 24, 16)
    assert evidence[0].source_excerpt is None
    assert not any(issue.code == "invalid_source_reference" for issue in issues)


def test_image_only_line_identity_remains_as_unverified_vision_candidate():
    stream = BytesIO()
    Image.new("RGB", (24, 16), "white").save(stream, format="PNG")
    parsed = parse_source("png", stream.getvalue(), None)
    result = quotation("37.80", "IMAGE1", "visual quotation line")
    result.lines[0].supplier_item_code = Fact(status="stated", raw_value="CTN-001",
        citations=[{"segment": "IMAGE1", "excerpt": "CTN-001"}])
    enforce_source_backed_line_identity(parsed, result)
    evidence, issues = check_evidence("image-source", parsed, result)
    assert result.lines[0].supplier_item_code.raw_value == "CTN-001"
    assert any(item.field_path == "lines.0.supplier_item_code" and item.validation_status == "unavailable" for item in evidence)
    assert not any(issue.code == "invalid_source_reference" for issue in issues)


def test_image_extraction_sends_original_as_multimodal_input(monkeypatch):
    calls = mock_sdk(monkeypatch, iter([provider_response()]))
    settings = Settings(_env_file=None, openai_api_key="isolated-test-key", openai_model="test-model")
    stream = BytesIO()
    Image.new("RGB", (10, 10), "white").save(stream, format="PNG")
    original = stream.getvalue()
    parsed = parse_source("png", original, None)
    answer = OpenAIExtractionProvider(settings).extract_image(parsed, original)
    assert answer.model == "configured-test-model"
    request = calls[0]
    user = request["input"][1]["content"]
    assert user[0]["type"] == "input_text"
    assert user[1]["type"] == "input_image"
    assert user[1]["image_url"].startswith("data:image/png;base64,")
    assert request["text"]["format"]["name"] == "supplier_document_extraction"


def test_questionnaire_candidate_mapping_is_limited_to_the_published_codes(monkeypatch):
    output = quotation().model_dump(mode="json")
    output["questionnaire_answers"] = [{
        "question_reference": None, "original_answer": None, "structured_answer": None,
        "answer_status": "not_stated", "documentary_evidence": None,
        "candidate_buyer_question_code": "Q-NOT-ISSUED", "mapping_status": "semantic_candidate",
        "answer_scope": None, "measurement_unit": None, "reporting_period": None,
        "supporting_document_references": [],
    }]
    calls = mock_sdk(monkeypatch, iter([provider_response(content=__import__("json").dumps(output))]))
    settings = Settings(_env_file=None, openai_api_key="isolated-test-key", openai_model="test-model")
    source = parse_source("text", b"Our answer: yes.", None)
    result = OpenAIExtractionProvider(settings).extract_contextual(source, {"issued_rfx": {"published_questionnaire": [{"code": "Q-001"}]}})
    answer = result.data.questionnaire_answers[0]
    assert answer.candidate_buyer_question_code is None and answer.mapping_status == "unmapped"
    assert "Q-001" in calls[0]["input"][1]["content"]


def test_certificate_role_directs_extraction_to_documentary_facts(monkeypatch):
    calls = mock_sdk(monkeypatch, iter([provider_response()]))
    settings = Settings(_env_file=None, openai_api_key="isolated-test-key", openai_model="test-model")
    source = parse_source("text", b"Synthetic certificate wording.", None)
    OpenAIExtractionProvider(settings).extract_contextual(source, {"document_role": "certificate"})
    instructions = calls[0]["input"][0]["content"]
    assert "certificate/support document" in instructions
    assert "Do not emit a questionnaire answer" in instructions


def test_non_questionnaire_source_answers_are_not_accepted_as_responses():
    result = quotation()
    result.questionnaire_answers.append({
        "question_reference": None, "original_answer": None, "structured_answer": None,
        "answer_status": "not_stated", "documentary_evidence": None,
        "candidate_buyer_question_code": "Q-001", "mapping_status": "semantic_candidate",
        "answer_scope": None, "measurement_unit": None, "reporting_period": None,
        "supporting_document_references": [],
    })
    enforce_document_role("supplier_response", result)
    assert not result.questionnaire_answers
    assert any(issue.code == "processing_limitation" and "Reclassify it as a questionnaire" in issue.message for issue in result.issues)


def test_explicit_questionnaire_and_email_answer_sources_are_retained():
    for role in ("questionnaire", "email_body"):
        result = quotation()
        result.questionnaire_answers.append({
            "question_reference": None, "original_answer": None, "structured_answer": None,
            "answer_status": "not_stated", "documentary_evidence": None,
            "candidate_buyer_question_code": "Q-001", "mapping_status": "semantic_candidate",
            "answer_scope": None, "measurement_unit": None, "reporting_period": None,
            "supporting_document_references": [],
        })
        enforce_document_role(role, result)
        assert len(result.questionnaire_answers) == 1


def test_email_itemized_price_rows_trigger_one_source_bounded_ai_recovery(monkeypatch):
    row = "CTN-001 (300x200x180 mm): INR 58/kg"
    source = parse_source("email_body", f"Current quote:\n{row}\nFreight is extra.".encode(), None)
    candidates = email_quote_row_candidates(source)
    assert len(candidates) == 1 and candidates[0].text == row
    recovered = quotation("58", candidates[0].id, row).model_dump(mode="json")
    recovered["lines"][0]["supplier_item_code"] = {
        "status": "stated", "raw_value": "CTN-001",
        "citations": [{"segment": candidates[0].id, "excerpt": row}],
    }
    initial = quotation().model_dump(mode="json")
    initial["issues"] = [{"code": "partial_extraction", "field_path": "lines",
        "message": "Only two explicit SKU-specific line prices were extracted; other listed prices appear in the source but were not expanded here."}]
    calls = mock_sdk(monkeypatch, iter([provider_response(content=__import__("json").dumps(initial)),
        provider_response(content=__import__("json").dumps(recovered))]))
    settings = Settings(_env_file=None, openai_api_key="isolated-test-key", openai_model="test-model")
    result = OpenAIExtractionProvider(settings).extract_contextual(source, {"document_role": "email_body"})
    assert len(calls) == 2 and len(result.data.lines) == 1
    assert result.data.lines[0].supplier_item_code.raw_value == "CTN-001"
    assert not any("other listed prices appear" in issue.message for issue in result.data.issues)
    retry_payload = calls[1]["input"][1]["content"]
    assert candidates[0].id in retry_payload and "focus_quote_rows" in retry_payload
    evidence, _ = check_evidence("email", source, result.data)
    assert any(item.field_path == "lines.0.quoted_price" and item.validation_status == "checked" for item in evidence)


def test_provider_rate_limit_retry_uses_bounded_retry_after(monkeypatch):
    from openai import APIStatusError
    import httpx
    limited = APIStatusError("rate limited", response=httpx.Response(429,
        headers={"retry-after": "3"}, request=httpx.Request("POST", "https://example.invalid")), body=None)
    calls = mock_sdk(monkeypatch, iter([limited, provider_response()]))
    waits = []
    monkeypatch.setattr(document_extraction, "sleep", waits.append)
    settings = Settings(_env_file=None, openai_api_key="isolated-test-key", openai_model="test-model")
    source = parse_source("text", b"Unit price: INR 37.80 per carton.", None)
    answer = OpenAIExtractionProvider(settings).extract(source)
    assert len(calls) == 2 and len(answer.attempts) == 2
    assert waits == [3.0]
    assert answer.attempts[0]["status_code"] == 429 and answer.attempts[0]["retry_delay_seconds"] == 3.0
    reset = APIStatusError("rate limited", response=httpx.Response(429,
        headers={"x-ratelimit-reset-requests": "250ms"}, request=httpx.Request("POST", "https://example.invalid")), body=None)
    assert _provider_retry_delay(reset, 2) == 0.25


def test_email_group_price_cannot_be_expanded_to_buyer_sku():
    source_text = "5-ply cartons: INR 42 per piece, MOQ 5,000."
    parsed = parse_source("email_body", source_text.encode(), None)
    line = quotation("42", "L1", source_text).lines[0]
    line.supplier_item_code = Fact(status="stated", raw_value="BX-001", citations=line.quoted_price.citations)
    line.referenced_buyer_sku = Fact(status="stated", raw_value="SKU-001", citations=line.quoted_price.citations)
    result = quotation("42", "L1", source_text)
    result.lines = [line]
    enforce_source_backed_line_identity(parsed, result)
    assert not result.lines
    assert any(issue.code == "partial_extraction" and "withheld" in issue.message for issue in result.issues)


def test_response_reconciliation_surfaces_different_values_without_choosing_one():
    first = quotation("37.80", "L1", "Unit price: INR 37.80 per carton.")
    second = quotation("39.20", "L1", "Unit price: INR 39.20 per carton.")
    for value in (first, second):
        value.lines[0].supplier_item_code = Fact(status="stated", raw_value="SUP-01", citations=[])
    rows = [SimpleNamespace(id="one", name="quote.docx", preview=SimpleNamespace(extraction=first)),
            SimpleNamespace(id="two", name="amendment.eml", preview=SimpleNamespace(extraction=second))]
    differences = _cross_document_variances(rows)
    assert len(differences) == 1
    assert differences[0]["field"] == "line.SUP-01.quoted_price"
    assert differences[0]["status"] == "review_required"
    assert [row["value"] for row in differences[0]["observations"]] == ["37.80", "39.20"]
