import json
from types import SimpleNamespace
from uuid import uuid4

from app.document_extraction import Fact
from app.sku_matching import not_quoted_line_ids, suggest_mapping


def fact(value, status="stated"):
    return Fact(status=status, raw_value=value if status == "stated" else None, citations=[])


def buyer(code="CTN-001", *, dimensions=(300, 200, 180), ply=3, gsm=120, material="Kraft"):
    line_id = uuid4()
    specs = {"length_mm": dimensions[0], "width_mm": dimensions[1], "height_mm": dimensions[2],
             "ply": ply, "gsm": gsm, "outer_liner": material}
    return SimpleNamespace(id=line_id, line_code=code,
        description=f"Carton {dimensions[0]} x {dimensions[1]} x {dimensions[2]} mm {ply}-ply",
        specifications_json=json.dumps(specs))


def quote(*, buyer_code=None, item_code=None, dimensions="300 x 200 x 180 mm", ply="3-ply", gsm="120 GSM", board="Kraft"):
    return SimpleNamespace(
        referenced_buyer_sku=fact(buyer_code) if buyer_code else None,
        supplier_item_code=fact(item_code) if item_code else None,
        dimensions=fact(dimensions) if dimensions else None,
        dimension_unit=fact("mm"),
        ply=fact(ply) if ply else None,
        gsm=fact(gsm) if gsm else None,
        bursting_strength=None,
        technical_specifications=fact(board) if board else None,
        raw_description=fact(f"Corrugated carton {dimensions or ''} {ply or ''} {board or ''}"),
    )


def test_exact_buyer_sku_maps_only_when_identifier_evidence_is_checked():
    line = buyer()
    result = suggest_mapping(0, quote(buyer_code="ctn 001"), [line], {"lines.0.referenced_buyer_sku"})
    assert result.status == "matched"
    assert result.suggested_rfx_line_id == line.id
    assert result.evidence_status == "checked"

    unverified = suggest_mapping(0, quote(buyer_code="CTN-001"), [line], set())
    assert unverified.status == "needs_review"
    assert unverified.suggested_rfx_line_id == line.id


def test_exact_identifier_does_not_override_ply_or_material_conflict():
    line = buyer()
    result = suggest_mapping(0, quote(buyer_code="CTN-001", ply="5-ply"), [line], {"lines.0.referenced_buyer_sku"})
    assert result.status == "specification_mismatch"
    assert result.candidates[0].specification_conflicts == ["ply"]


def test_unique_dimension_and_ply_match_is_gated_by_source_evidence():
    line = buyer()
    result = suggest_mapping(0, quote(), [line], {"lines.0.dimensions", "lines.0.ply"})
    assert result.status == "matched"
    assert result.suggested_rfx_line_id == line.id

    unverified = suggest_mapping(0, quote(), [line], set())
    assert unverified.status == "needs_review"


def test_equal_technical_candidates_are_ambiguous_without_autoselection():
    first, second = buyer("CTN-001"), buyer("CTN-002")
    result = suggest_mapping(0, quote(), [first, second], {"lines.0.dimensions", "lines.0.ply"})
    assert result.status == "ambiguous"
    assert result.suggested_rfx_line_id is None
    assert {row.rfx_line_id for row in result.candidates} == {first.id, second.id}


def test_no_candidate_is_unmatched_and_does_not_invent_a_quote():
    unrelated = buyer(dimensions=(700, 800, 900), ply=7, gsm=300, material="Recycled")
    result = suggest_mapping(0, quote(dimensions="300 x 200 x 180 mm", ply="3-ply", board="Kraft"), [unrelated])
    assert result.status == "unmatched"
    assert result.suggested_rfx_line_id is None
    assert not_quoted_line_ids([unrelated], [result]) == [unrelated.id]


def test_missing_offer_is_not_quoted_and_ambiguous_candidate_is_not_called_missing():
    first, second, third = buyer("CTN-001"), buyer("CTN-002"), buyer("CTN-003", dimensions=(500, 400, 300))
    ambiguous = suggest_mapping(0, quote(), [first, second, third], set())
    assert ambiguous.status == "ambiguous"
    assert not_quoted_line_ids([first, second, third], [ambiguous]) == [third.id]

