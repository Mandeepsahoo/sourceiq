"""Deterministic, evidence-gated SKU mapping suggestions for Phase 8A."""

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


MappingStatus = Literal["matched", "needs_review", "ambiguous", "specification_mismatch", "unmatched"]


class MappingCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rfx_line_id: UUID
    line_code: str
    score: float = Field(ge=0, le=1)
    matching_attributes: list[str]
    specification_conflicts: list[str]


class MappingSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_index: int = Field(ge=0)
    status: MappingStatus
    suggested_rfx_line_id: UUID | None
    candidates: list[MappingCandidate]
    rationale: str
    evidence_status: Literal["checked", "review_required", "unavailable"]


class SemanticCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_code: str = Field(min_length=1, max_length=160)
    confidence: float = Field(ge=0, le=1)
    matching_attributes: list[str] = Field(max_length=12)
    specification_conflicts: list[str] = Field(max_length=12)
    rationale: str = Field(min_length=1, max_length=500)


class SemanticLineSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_index: int = Field(ge=0)
    candidates: list[SemanticCandidate] = Field(max_length=3)


class SemanticSuggestionSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    suggestions: list[SemanticLineSuggestion] = Field(max_length=200)


_DIMENSION = re.compile(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)(?:\s*(mm|cm|in(?:ch(?:es)?)?))?", re.I)
_PLY = re.compile(r"\b(\d+)\s*[- ]?ply\b", re.I)
_GSM = re.compile(r"\b(\d{2,4})\s*gsm\b|\b(?:kraft|recycled)[- ](\d{2,4})\b", re.I)
_MATERIAL = re.compile(r"\b(kraft|recycled|virgin|testliner|fluting|white[- ]top)\b", re.I)
_BURST = re.compile(r"\b(?:burst(?:ing)?(?: strength)?|bf|kpa)\D{0,10}(\d+(?:\.\d+)?)\s*(kpa|psi|bf)?\b", re.I)
FEATURES = ("dimensions_mm", "ply", "gsm", "material", "burst_strength")


def _fact(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, dict):
        if value.get("status") != "stated":
            return None
        value = value.get("raw_value")
    else:
        status = getattr(value, "status", None)
        if status is not None and status != "stated":
            return None
        value = getattr(value, "raw_value", value)
    return str(value).strip() if value is not None and str(value).strip() else None


def _as_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        match = re.search(r"[+-]?\d+(?:\.\d+)?", str(value).replace(",", ""))
        return Decimal(match.group()) if match else None
    except (InvalidOperation, ValueError):
        return None


def _dimension_tuple(value: str, unit: str | None = None) -> tuple[Decimal, Decimal, Decimal] | None:
    match = _DIMENSION.search(value)
    if not match:
        return None
    numbers = [_as_decimal(match.group(index)) for index in (1, 2, 3)]
    if any(number is None for number in numbers):
        return None
    unit = (match.group(4) or unit or "mm").casefold().strip()
    factor = Decimal("25.4") if unit.startswith("in") else Decimal("10") if unit == "cm" else Decimal("1")
    return tuple((number * factor).normalize() for number in numbers)  # type: ignore[union-attr,return-value]


def _features(text: str, structured: dict[str, Any] | None = None) -> dict[str, Any]:
    structured = structured or {}
    flattened = " ".join(f"{key.replace('_', ' ')} {value}" for key, value in structured.items() if value is not None)
    combined = f"{text} {flattened}".casefold()
    dims = None
    lengths = [_as_decimal(structured.get(key)) for key in ("length_mm", "width_mm", "height_mm")]
    if all(value is not None for value in lengths):
        dims = tuple(value.normalize() for value in lengths if value is not None)
    else:
        dims = _dimension_tuple(combined)
    ply_value = structured.get("ply")
    ply_match = _PLY.search(combined)
    ply_value_match = _PLY.search(str(ply_value)) if ply_value is not None else None
    ply = ply_value_match.group(1) if ply_value_match else str(ply_value).strip().casefold() if ply_value is not None else (ply_match.group(1) if ply_match else None)
    gsm_value = structured.get("gsm")
    gsm_match = _GSM.search(combined)
    gsm = _as_decimal(gsm_value) if gsm_value is not None else _as_decimal(gsm_match.group(1) or gsm_match.group(2)) if gsm_match else None
    material_value = next((structured.get(key) for key in ("outer_liner", "material", "paper_grade", "board_material") if structured.get(key)), None)
    material_match = _MATERIAL.search(str(material_value)) if material_value else None
    material_match = material_match or _MATERIAL.search(combined)
    material = material_match.group(1).casefold().replace(" ", "-") if material_match else None
    burst_value = next((structured.get(key) for key in ("minimum_bursting_strength_kpa", "burst_strength", "bursting_strength") if structured.get(key) is not None), None)
    burst_match = _BURST.search(combined)
    burst = _as_decimal(burst_value) if burst_value is not None else _as_decimal(burst_match.group(1)) if burst_match else None
    return {"dimensions_mm": dims, "ply": ply, "gsm": gsm, "material": material, "burst_strength": burst}


def _canonical(line: Any) -> tuple[dict[str, Any], str]:
    try:
        specs = json.loads(line.specifications_json or "{}")
    except (TypeError, json.JSONDecodeError):
        specs = {}
    description = getattr(line, "description", "") or ""
    requirements = specs.get("requirements_text", "") if isinstance(specs, dict) else ""
    return _features(f"{description} {requirements}", specs if isinstance(specs, dict) else {}), f"{description} {requirements}"


def _quotation(line: Any) -> tuple[dict[str, Any], str, dict[str, str | None]]:
    facts = {
        "referenced_buyer_sku": _fact(getattr(line, "referenced_buyer_sku", None)),
        "supplier_item_code": _fact(getattr(line, "supplier_item_code", None)),
        "dimensions": _fact(getattr(line, "dimensions", None)),
        "dimension_unit": _fact(getattr(line, "dimension_unit", None)),
        "ply": _fact(getattr(line, "ply", None)),
        "gsm": _fact(getattr(line, "gsm", None)),
        "bursting_strength": _fact(getattr(line, "bursting_strength", None)),
        "technical_specifications": _fact(getattr(line, "technical_specifications", None)),
        "raw_description": _fact(getattr(line, "raw_description", None)),
    }
    combined = " ".join(value or "" for value in facts.values())
    structured = {key: value for key, value in facts.items() if value is not None and key not in {"raw_description", "technical_specifications", "referenced_buyer_sku", "supplier_item_code"}}
    return _features(combined, structured), combined, facts


def _normal_code(value: str | None) -> str:
    return re.sub(r"[^A-Z0-9]+", "", (value or "").upper())


def _spec_compare(left: dict[str, Any], right: dict[str, Any]) -> tuple[list[str], list[str]]:
    matches: list[str] = []
    conflicts: list[str] = []
    for key in FEATURES:
        first, second = left.get(key), right.get(key)
        if first is None or second is None:
            continue
        if first == second:
            matches.append(key)
        else:
            conflicts.append(key)
    return matches, conflicts


def _evidence_ok(line_index: int, fields: list[str], checked_fields: set[str], prefix: str) -> bool:
    return any(f"{prefix}.{line_index}.{field}" in checked_fields for field in fields)


def suggest_mapping(line_index: int, quotation_line: Any, buyer_lines: list[Any], checked_fields: set[str] | None = None, evidence_prefix: str = "lines") -> MappingSuggestion:
    """Suggest a mapping without accepting it; checked evidence gates automatic matches."""
    checked_fields = checked_fields or set()
    q_features, q_text, facts = _quotation(quotation_line)
    code_candidates: dict[str, Any] = {}
    ref_code = _normal_code(facts["referenced_buyer_sku"])
    item_code = _normal_code(facts["supplier_item_code"])
    for buyer in buyer_lines:
        code = _normal_code(getattr(buyer, "line_code", ""))
        if code and code in {ref_code, item_code}:
            code_candidates[str(buyer.id)] = buyer

    if ref_code and item_code:
        referenced = next((line for line in buyer_lines if _normal_code(line.line_code) == ref_code), None)
        supplier_match = next((line for line in buyer_lines if _normal_code(line.line_code) == item_code), None)
        if referenced and supplier_match and referenced.id != supplier_match.id:
            candidates = [MappingCandidate(rfx_line_id=line.id, line_code=line.line_code, score=1, matching_attributes=["conflicting_identifiers"], specification_conflicts=[]) for line in (referenced, supplier_match)]
            return MappingSuggestion(line_index=line_index, status="ambiguous", suggested_rfx_line_id=None, candidates=candidates, rationale="The stated buyer SKU and supplier item code point to different RFx lines.", evidence_status="review_required")

    if code_candidates:
        candidate = next(iter(code_candidates.values())) if len(code_candidates) == 1 else None
        if candidate is None:
            rows = [MappingCandidate(rfx_line_id=line.id, line_code=line.line_code, score=1, matching_attributes=["identifier"], specification_conflicts=[]) for line in code_candidates.values()]
            return MappingSuggestion(line_index=line_index, status="ambiguous", suggested_rfx_line_id=None, candidates=rows, rationale="The supplier line contains identifiers matching multiple buyer SKUs.", evidence_status="review_required")
        b_features, _ = _canonical(candidate)
        matches, conflicts = _spec_compare(q_features, b_features)
        id_field = "referenced_buyer_sku" if ref_code == _normal_code(candidate.line_code) else "supplier_item_code"
        id_checked = f"{evidence_prefix}.{line_index}.{id_field}" in checked_fields
        status: MappingStatus = "specification_mismatch" if conflicts else "matched" if id_checked else "needs_review"
        evidence = "checked" if id_checked else "review_required"
        row = MappingCandidate(rfx_line_id=candidate.id, line_code=candidate.line_code, score=1.0,
                               matching_attributes=["exact_identifier", *matches], specification_conflicts=conflicts)
        reason = "Exact buyer SKU identifier; no observed technical conflict." if not conflicts else "Exact code is contradicted by technical attributes: " + ", ".join(conflicts) + "."
        if not id_checked and not conflicts:
            reason += " Identifier citation is not checked, so buyer confirmation is required."
        return MappingSuggestion(line_index=line_index, status=status, suggested_rfx_line_id=candidate.id,
                                 candidates=[row], rationale=reason, evidence_status=evidence)

    ranked: list[tuple[Any, list[str], list[str]]] = []
    for buyer in buyer_lines:
        b_features, b_text = _canonical(buyer)
        matches, conflicts = _spec_compare(q_features, b_features)
        same_dimensions = "dimensions_mm" in matches
        same_ply = "ply" in matches
        exact_description = " ".join(q_text.casefold().split()) == " ".join(b_text.casefold().split()) and bool(q_text.strip())
        if (same_dimensions and same_ply) or exact_description or (same_dimensions and matches):
            ranked.append((buyer, matches, conflicts))
    ranked.sort(key=lambda item: (bool(item[2]), -len(item[1]), item[0].line_code))
    candidates = [MappingCandidate(rfx_line_id=buyer.id, line_code=buyer.line_code,
        score=round(len(matches) / max(1, len(set(matches) | set(conflicts))), 3),
        matching_attributes=matches, specification_conflicts=conflicts) for buyer, matches, conflicts in ranked[:5]]
    if not ranked:
        return MappingSuggestion(line_index=line_index, status="unmatched", suggested_rfx_line_id=None, candidates=[],
            rationale="No RFx line has sufficient identifier or technical overlap to suggest a match.", evidence_status="unavailable")
    top = ranked[0]
    next_score = len(ranked[1][1]) if len(ranked) > 1 else -1
    if top[2]:
        status = "specification_mismatch"
        rationale = "The closest technical candidate conflicts on " + ", ".join(top[2]) + "."
        suggested = top[0].id
    elif len(ranked) > 1 and len(top[1]) == next_score:
        status = "ambiguous"
        rationale = "Multiple RFx lines have equally strong technical overlap; no SKU was selected."
        suggested = None
    else:
        sufficient = "dimensions_mm" in top[1] and "ply" in top[1]
        evidence_ok = _evidence_ok(line_index, ["dimensions", "ply", "technical_specifications"], checked_fields, evidence_prefix)
        status = "matched" if sufficient and evidence_ok else "needs_review"
        rationale = "Unique technical candidate." if sufficient else "Possible technical candidate; key identifying attributes are incomplete."
        if not evidence_ok:
            rationale += " Supporting source evidence is not checked."
        suggested = top[0].id
    ev = "checked" if _evidence_ok(line_index, ["dimensions", "ply", "technical_specifications"], checked_fields, evidence_prefix) else "review_required"
    return MappingSuggestion(line_index=line_index, status=status, suggested_rfx_line_id=suggested,
        candidates=candidates, rationale=rationale, evidence_status=ev)


def not_quoted_line_ids(buyer_lines: list[Any], suggestions: list[MappingSuggestion]) -> list[UUID]:
    """Return lines with no supported candidate; uncertain candidates are not mislabeled missing."""
    potential = {candidate.rfx_line_id for suggestion in suggestions for candidate in suggestion.candidates}
    return [line.id for line in buyer_lines if line.id not in potential]
