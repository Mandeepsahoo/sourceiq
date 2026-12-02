import json
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlmodel import Session, select

from app.config import Settings
from app.main import create_app
from app.models import RFxRequirementImport


HEADERS = ["Item code", "Description", "Quantity", "UOM", "Specifications"]


def mapping(sheet_id=1, header_row=1, **overrides):
    return {
        "sheet_id": sheet_id, "header_row": header_row, "item_code": 1, "description": 2,
        "quantity": 3, "uom": 4, "specifications": [5], "delivery_requirement": None,
        "review_reason": None, **overrides,
    }


def provider_response(layouts, status="completed", reason=None):
    return SimpleNamespace(
        id="mock-mapping-id", status=status,
        output_text=json.dumps({"sheets": layouts}),
        incomplete_details=SimpleNamespace(reason=reason) if reason else None,
        usage=SimpleNamespace(input_tokens=180, output_tokens=70),
    )


def client_with_mapping(tmp_path, monkeypatch, *responses):
    calls = []
    responses = iter(responses)

    def create(**kwargs):
        calls.append(kwargs)
        return next(responses)

    fake = SimpleNamespace(responses=SimpleNamespace(create=create))
    monkeypatch.setattr("app.rfx_copilot.OpenAI", lambda **_: fake)
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path / 'import.db'}",
        openai_api_key="isolated-test-key", openai_model="isolated-test-model",
    )
    return settings, calls


def make_workbook(rows, *, title=False, other_sheet=False, headers=None):
    book = Workbook()
    sheet = book.active
    if other_sheet:
        sheet.title = "Read Me"
        sheet.append(["Instructions for procurement"])
        sheet = book.create_sheet("Buyer Requirements")
    else:
        sheet.title = "Buyer Requirements"
    if title:
        sheet.append(["Corrugated packaging buyer requirements"])
    sheet.append(headers or HEADERS)
    for row in rows:
        sheet.append(row)
    if title:
        sheet.append(["Grand Total", None, 42])
        sheet.cell(row=sheet.max_row + 1, column=1).font = Font(bold=True)
    stream = BytesIO()
    book.save(stream)
    book.close()
    return stream.getvalue()


def upload(client, url, content, filename="requirements.xlsx"):
    response = client.post(f"{url}/import", files={"file": (filename, content)})
    assert response.status_code == 200, response.text
    return response.json()


def new_draft(client):
    result = client.post("/api/rfx/conversations")
    assert result.status_code == 201
    return f"/api/rfx/conversations/{result.json()['conversation_id']}"


@pytest.mark.parametrize("bad_header", [False, True])
def test_reordered_item_row_cannot_be_selected_and_lost_as_a_header(tmp_path, monkeypatch, bad_header):
    headers = ["Compliance and build notes", "Order horizon count", "Catalog reference", "Pack denomination", "Requested article"]
    rows = [
        ["Helmet certification evidence", 125, "PPE-01", "each", "Helmet"],
        ["Reflective class 2", 50, "PPE-02", "pieces", "Jacket"],
        ["Cut protection", 40, "PPE-03", "pairs", "Gloves"],
        ["Inspection report", 15, "PPE-04", "sets", "Harness"],
    ]
    response = provider_response([mapping(
        header_row=2 if bad_header else 1, item_code=3, description=5, quantity=2, uom=4, specifications=[1],
    )])
    settings, calls = client_with_mapping(tmp_path, monkeypatch, response)
    with TestClient(create_app(settings)) as client:
        result = upload(client, new_draft(client), make_workbook(rows, headers=headers))
    candidates = json.loads(calls[0]["input"][-1]["content"])[0]["candidate_headers"]
    assert [header["row"] for header in candidates] == [1]
    dispositions = {row["row"]: row for row in result["requirement_import"]["rows"]}
    assert set(dispositions) == {1, 2, 3, 4, 5}
    if bad_header:
        assert result["requirement_import"]["status"] == "requires_review"
        assert not result["line_items"]
        assert dispositions[2]["status"] == "requires_review"
    else:
        assert [line["line_code"] for line in result["line_items"]] == [row[2] for row in rows]
        assert [line["source_reference"]["row"] for line in result["line_items"]] == [2, 3, 4, 5]


def test_item_before_a_later_valid_header_requires_review(tmp_path, monkeypatch):
    content = make_workbook(
        [HEADERS, ["SKU-02", "Second carton", 5, "pcs", "5-ply"]],
        headers=["SKU-01", "First carton", 3, "pcs", "3-ply"],
    )
    settings, _ = client_with_mapping(tmp_path, monkeypatch, provider_response([mapping(header_row=2)]))
    with TestClient(create_app(settings)) as client:
        result = upload(client, new_draft(client), content)
    assert result["requirement_import"]["status"] == "requires_review"
    assert not result["line_items"]
    assert result["requirement_import"]["rows"][0]["status"] == "requires_review"
    assert result["requirement_import"]["rows"][0]["item_code"] == "SKU-01"


def test_reconciles_thirty_rows_and_preserves_the_rfx_across_reopen(tmp_path, monkeypatch):
    rows = [[f"SKU-{index:03}", f"Carton {index:02}", index * 100, "PCS", "5-ply"] for index in range(1, 31)]
    rows.insert(4, [None] * 5)
    content = make_workbook(rows, title=True, other_sheet=True)
    settings, calls = client_with_mapping(tmp_path, monkeypatch, provider_response([mapping(2, 2)]))
    app = create_app(settings)
    with TestClient(app) as client:
        url = new_draft(client)
        original = client.patch(f"{url}/draft", json={
            "title": "Existing procurement", "objective": "Cartons", "delivery_location": "Gurugram",
            "response_deadline": "2026-12-10T18:00:00+05:30", "base_currency": "INR",
            "commercial_terms": "12 months. Net 45 days.",
            "questionnaire": [{"question_code": "Q-01", "prompt": "ISO 9001 evidence?", "mandatory": True}],
        }).json()
        first = upload(client, url, content)
        first_report = first["requirement_import"]
        assert first_report["status"] == "imported"
        assert first_report["worksheet_rows"] == {"Read Me": 1, "Buyer Requirements": 35}
        assert first_report["detected_count"] == first_report["mapped_count"] == first_report["imported_count"] == 30
        assert first_report["excluded_count"] == 6
        assert first_report["failed_count"] == first_report["review_count"] == 0
        assert first_report["provider"]["mapped_worksheets"] == 1
        assert first_report["provider"]["output_tokens"] == 70
        assert len(first["line_items"]) == 30
        for index, line in enumerate(first["line_items"], 1):
            assert line["line_code"] == f"SKU-{index:03}"
            assert line["requested_quantity"] == f"{index * 100}.0000"
            assert line["requested_uom"] == "PCS"
            assert line["source_reference"]["worksheet"] == "Buyer Requirements"
            assert line["source_reference"]["row"] == index + 2 + (index >= 5)
        for field in ("event", "version", "questionnaire"):
            assert first[field] == original[field]
        retry = upload(client, url, content, "renamed-copy.xlsx")
        assert retry["requirement_import"]["status"] == "already_imported"
        assert retry["requirement_import"]["imported_count"] == 0
        assert retry["line_items"] == first["line_items"]
        with Session(app.state.engine) as session:
            saved = session.exec(select(RFxRequirementImport)).one()
            assert saved.original_file == content
    assert len(calls) == 1
    assert "SKU-030" not in calls[0]["input"][-1]["content"]
    with TestClient(create_app(settings)) as reopened:
        persisted = reopened.get(url).json()
        assert persisted["line_items"] == first["line_items"]
        assert persisted["requirement_import"] == first_report


@pytest.mark.parametrize("column, reason", [(2, "quantity"), (3, "unit of measure"), (0, "item code")])
def test_missing_values_block_whole_import_without_fabrication(tmp_path, monkeypatch, column, reason):
    bad = ["SKU-02", "Second carton", 400, "pieces", "3-ply"]
    bad[column] = None
    content = make_workbook([["SKU-01", "First carton", 100, "pieces", "3-ply"], bad])
    settings, _ = client_with_mapping(tmp_path, monkeypatch, provider_response([mapping()]))
    with TestClient(create_app(settings)) as client:
        result = upload(client, new_draft(client), content)
    report = result["requirement_import"]
    assert result["line_items"] == []
    assert report["detected_count"] == 2
    assert report["review_count"] == report["mapped_count"] == 1
    assert report["imported_count"] == 0
    assert report["rows"][-1]["row"] == 3
    assert reason in report["rows"][-1]["reason"]


def test_duplicate_codes_flag_each_row_without_collapsing(tmp_path, monkeypatch):
    settings, _ = client_with_mapping(tmp_path, monkeypatch, provider_response([mapping()]))
    content = make_workbook([[code, "Carton", qty, "pieces", "3-ply"] for code, qty in [("SKU-1", 5), ("sku-1", 8)]])
    with TestClient(create_app(settings)) as client:
        result = upload(client, new_draft(client), content)
    assert result["line_items"] == []
    report = result["requirement_import"]
    assert report["review_count"] == 2 and report["detected_count"] == 2
    assert [row["row"] for row in report["rows"] if "Duplicate" in (row["reason"] or "")] == [2, 3]


def test_conflicting_headers_and_ambiguous_units_need_review(tmp_path, monkeypatch):
    settings, _ = client_with_mapping(tmp_path, monkeypatch, provider_response([mapping()]), provider_response([mapping()]))
    with TestClient(create_app(settings)) as client:
        url = new_draft(client)
        headers = upload(client, url, make_workbook([["SKU-1", "Carton", 500, "pieces", "3-ply", 800]], headers=[*HEADERS, "Annual quantity"]))
        units = upload(client, url, make_workbook([["SKU-1", "Carton", 500, "pieces or cartons", "3-ply"]]))
    assert headers["line_items"] == units["line_items"] == []
    assert "ambiguous required columns" in headers["requirement_import"]["rows"][-1]["reason"]
    assert "unit of measure" in units["requirement_import"]["rows"][-1]["reason"]


@pytest.mark.parametrize("row_count", [50, 100])
def test_model_maps_one_header_and_preserves_long_text_for_large_workbooks(tmp_path, monkeypatch, row_count):
    spec = "Retain the manufacturer's dimensional drawing and the specification exactly. " * 85
    content = make_workbook([[f"X-{index:03}", "Long spec carton", index, "each", spec] for index in range(1, row_count + 1)])
    settings, calls = client_with_mapping(tmp_path, monkeypatch, provider_response([mapping()]))
    with TestClient(create_app(settings)) as client:
        result = upload(client, new_draft(client), content)
    assert result["requirement_import"]["imported_count"] == row_count
    assert all(item["specifications"] == spec for item in result["line_items"])
    assert len(calls) == 1
    assert f"X-{row_count:03}" not in calls[0]["input"][-1]["content"]
    assert spec not in calls[0]["input"][-1]["content"]


@pytest.mark.parametrize("failure", ["missing_sheet", "truncated"])
def test_incomplete_provider_output_has_no_writes_and_same_file_can_retry(tmp_path, monkeypatch, failure):
    bad = provider_response([]) if failure == "missing_sheet" else provider_response([], "incomplete", "max_output_tokens")
    settings, calls = client_with_mapping(tmp_path, monkeypatch, bad, provider_response([mapping()]))
    content = make_workbook([["X-01", "Carton", 200, "pieces", "5-ply"]])
    with TestClient(create_app(settings)) as client:
        url = new_draft(client)
        failed = upload(client, url, content)
        assert failed["line_items"] == []
        report = failed["requirement_import"]
        assert report["status"] == "failed"
        assert report["detected_count"] == report["review_count"] == 1
        assert report["provider"]["incomplete_reason"] == ("max_output_tokens" if failure == "truncated" else None)
        assert client.get(url).json()["requirement_import"] is None
        success = upload(client, url, content)
        assert success["requirement_import"]["imported_count"] == 1
    assert len(calls) == 2


def test_csv_preserves_leading_zeros_and_duplicate_draft_code_is_visible(tmp_path, monkeypatch):
    first = b"Item code,Description,Quantity,UOM,Specifications\r\n0007,Carton,100,pcs,5-ply"
    second = first.replace(b"100", b"101")
    settings, _ = client_with_mapping(tmp_path, monkeypatch, provider_response([mapping()]), provider_response([mapping()]))
    with TestClient(create_app(settings)) as client:
        url = new_draft(client)
        saved = upload(client, url, first, "requirements.csv")
        blocked = upload(client, url, second, "other.csv")
        invalid = client.post(f"{url}/import", files={"file": ("broken.xlsx", b"not a zip")})
    assert saved["line_items"][0]["line_code"] == "0007"
    assert blocked["line_items"] == saved["line_items"]
    assert blocked["requirement_import"]["review_count"] == 1
    assert "already exists" in blocked["requirement_import"]["rows"][-1]["reason"]
    assert invalid.status_code == 422
