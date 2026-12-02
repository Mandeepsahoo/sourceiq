import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field as PydanticField, ValidationError

from app.config import Settings
from app.datetime_utils import normalize_calendar_date, normalize_datetime_utc
from app.rfx_rules import ProcurementBasis, require_unique_skus


# ISO 4217 List One, 2026-09-17, codes with numeric minor units.
# https://www.six-group.com/en/products-services/financial-information/market-reference-data/data-standards.html
_CURRENCY_CODES = frozenset("""
AED AFN ALL AMD AOA ARS AUD AWG AZN BAM BBD BDT BHD BIF BMD
BND BOB BOV BRL BSD BTN BWP BYN BZD CAD CDF CHE CHF CHW CLF
CLP CNY COP COU CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB
EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF
IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW
KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT
MOP MRU MUR MVR MWK MXN MXV MYR MZN NAD NGN NIO NOK NPR NZD
OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD
SCR SDG SEK SGD SHP SLE SOS SRD SSP STN SVC SYP SZL THB TJS
TMT TND TOP TRY TTD TWD TZS UAH UGX USD USN UYI UYU UYW UZS
VED VES VND VUV WST XAD XAF XCD XCG XOF XPF YER ZAR ZMW ZWG
""".split())
_CONTRACT_START = re.compile(
    r"\b(?:commenc(?:ing|es|ement(?:\s+date)?)|contract\s+(?:start(?:s|\s+date)?|effective\s+date))"
    r"(?:\s+(?:on|is|from|of))*\s*[:=-]?\s*"
    r"(?=\d|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d)",
    re.IGNORECASE,
)
_WRITTEN_DATE = re.compile(
    r"\d{4}-\d{2}-\d{2}\b|\d{1,2}\s+[a-z]+\s+\d{4}\b|[a-z]+\s+\d{1,2},?\s+\d{4}\b",
    re.IGNORECASE,
)


def normalize_base_currency(value: str) -> str:
    code = value.strip().upper()
    if code and code not in _CURRENCY_CODES:
        raise ValueError("Base currency must be a supported ISO 4217 code, such as INR or USD.")
    return code


def contract_commencement(terms: str) -> date | None:
    dates = set()
    for mention in _CONTRACT_START.finditer(terms):
        candidate = _WRITTEN_DATE.match(terms, mention.end())
        if candidate is None:
            raise ValueError("Provide the contract commencement date in YYYY-MM-DD format.")
        value = candidate.group()
        if value[0:4].isdigit():
            dates.add(date.fromisoformat(value))
            continue
        for pattern in ("%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y"):
            try:
                dates.add(datetime.strptime(value.replace(",", ""), pattern).date())
                break
            except ValueError:
                continue
        else:
            raise ValueError("Provide the contract commencement date in YYYY-MM-DD format.")
    if len(dates) > 1:
        raise ValueError("Resolve the conflicting contract commencement dates.")
    return next(iter(dates), None)


class DraftLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_code: str = PydanticField(min_length=1, max_length=32)
    description: str = PydanticField(min_length=1, max_length=500)
    specifications: str = PydanticField(default="", max_length=100_000)
    requested_quantity: str | None = None
    requested_uom: str | None = PydanticField(default=None, max_length=40)
    delivery_requirement: str | None = PydanticField(default=None, max_length=500)


class DraftQuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_code: str = PydanticField(min_length=1, max_length=24)
    prompt: str = PydanticField(min_length=1, max_length=1200)
    answer_type: str = PydanticField(default="text", max_length=32)
    mandatory: bool = False
    evidence_required: bool | None = None
    evaluation_rule: str | None = PydanticField(default=None, max_length=1000)


class DraftPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = PydanticField(default=None, max_length=160)
    objective: str | None = PydanticField(default=None, max_length=2000)
    delivery_location: str | None = PydanticField(default=None, max_length=300)
    delivery_date: str | None = None
    response_deadline: str | None = None
    base_currency: str | None = None
    commercial_terms: str | None = PydanticField(default=None, max_length=5000)
    buyer_private_notes: str | None = PydanticField(default=None, max_length=8000)
    procurement_basis: ProcurementBasis | None = None
    unresolved_requirements: list[Annotated[str, PydanticField(min_length=1, max_length=300)]] | None = PydanticField(default=None, max_length=30)
    line_items: list[DraftLineInput] | None = None
    questionnaire: list[DraftQuestionInput] | None = None
    remove_line_codes: list[Annotated[str, PydanticField(min_length=1, max_length=32)]] | None = None
    remove_question_codes: list[Annotated[str, PydanticField(min_length=1, max_length=24)]] | None = None


class RejectedDraftChange(BaseModel):
    field: str
    label: str
    reason: str


FIELD_LABELS = {
    "title": "RFx title",
    "objective": "Sourcing objective",
    "delivery_location": "Delivery locations",
    "delivery_date": "One-time delivery date",
    "response_deadline": "Supplier response deadline",
    "base_currency": "Base currency",
    "commercial_terms": "Commercial terms",
    "buyer_private_notes": "Buyer-only notes",
    "line_items": "Line items",
    "questionnaire": "Supplier questionnaire",
    "remove_line_codes": "Remove line items",
    "remove_question_codes": "Remove supplier questions",
    "draft": "Draft update",
    "reply": "Co-pilot reply",
}

LINE_SCHEMA = {
    "type": "object",
    "properties": {
        "line_code": {"type": "string", "description": "Stable item code, 1 to 32 characters. Preserve the existing code when updating an item."},
        "description": {"type": "string"},
        "specifications": {"type": "string"},
        "requested_quantity": {"type": ["string", "null"]},
        "requested_uom": {"type": ["string", "null"]},
        "delivery_requirement": {"type": ["string", "null"]},
    },
    "required": [
        "line_code",
        "description",
        "specifications",
        "requested_quantity",
        "requested_uom",
        "delivery_requirement",
    ],
    "additionalProperties": False,
}
QUESTION_SCHEMA = {
    "type": "object",
    "properties": {
        "question_code": {"type": "string", "minLength": 1, "maxLength": 24, "description": "Unique stable identifier. Use short codes such as Q-001 for new questions and keep existing codes for edits."},
        "prompt": {"type": "string", "minLength": 1, "maxLength": 1200, "description": "Buyer-facing question."},
        "answer_type": {"type": "string", "maxLength": 32, "description": "Short answer type, for example text, yes_no, numeric, or file_upload."},
        "mandatory": {"type": "boolean"},
    },
    "required": ["question_code", "prompt", "answer_type", "mandatory"],
    "additionalProperties": False,
}
PATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": ["string", "null"]},
        "objective": {
            "type": ["string", "null"],
            "description": "Buyer-provided sourcing objective and scope. Keep any stated planned SKU count, packaging grades, materials and scope limits here even when the buyer will supply individual lines later.",
        },
        "delivery_location": {"type": ["string", "null"]},
        "delivery_date": {
            "type": ["string", "null"],
            "description": "Only an explicit, one-time delivery date in YYYY-MM-DD. A contract start, duration, recurring delivery schedule, or PO lead time belongs in commercial_terms. Use null if no one-time date was provided.",
        },
        "response_deadline": {
            "type": ["string", "null"],
            "description": "Supplier response cutoff in ISO 8601. Use a numeric UTC offset for an explicitly zoned time, or YYYY-MM-DD for a date-only cutoff.",
        },
        "base_currency": {"type": ["string", "null"]},
        "commercial_terms": {
            "type": ["string", "null"],
            "description": "Supplier-facing contract, volume, payment, pricing, currency, freight/tax, lead time and award terms. Exclude internal budget, negotiation strategy and private notes.",
        },
        "buyer_private_notes": {"type": ["string", "null"], "description": "Buyer-only notes including any internal budget, private instructions or negotiation strategy. Preserve previous private notes when adding information."},
        "line_items": {"type": ["array", "null"], "items": LINE_SCHEMA},
        "questionnaire": {"type": ["array", "null"], "items": QUESTION_SCHEMA},
        "remove_line_codes": {
            "type": ["array", "null"], "items": {"type": "string", "minLength": 1, "maxLength": 32},
            "description": "Exact saved line codes the buyer explicitly requested to delete. Null otherwise.",
        },
        "remove_question_codes": {
            "type": ["array", "null"], "items": {"type": "string", "minLength": 1, "maxLength": 24},
            "description": "Exact saved question codes the buyer explicitly requested to delete. Null otherwise.",
        },
    },
    "required": [
        "title",
        "objective",
        "delivery_location",
        "delivery_date",
        "response_deadline",
        "base_currency",
        "commercial_terms",
        "buyer_private_notes",
        "line_items",
        "questionnaire",
        "remove_line_codes",
        "remove_question_codes",
    ],
    "additionalProperties": False,
}
def parse_requested_quantity(value: str | None) -> Decimal | None:
    if value is None:
        return None
    candidate = value.strip()
    if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", candidate):
        raise ValueError("Quantity must be a positive number with no unit suffix.")
    try:
        quantity = Decimal(candidate.replace(",", ""))
    except InvalidOperation as error:
        raise ValueError("Quantity must be a positive number.") from error
    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero.")
    return quantity


def rejected_change(field: str, reason: str) -> RejectedDraftChange:
    return RejectedDraftChange(
        field=field,
        label=FIELD_LABELS.get(field, "Unsupported draft field"),
        reason=reason,
    )


def validate_model_patch(
    values: Any, settings: Settings, allowed_fields: set[str] | None = None
) -> tuple[dict[str, Any], dict[str, RejectedDraftChange]]:
    if not isinstance(values, dict):
        issue = rejected_change("draft", "The AI output must be a draft object.")
        return {}, {issue.field: issue}
    accepted: dict[str, Any] = {}
    rejected: dict[str, RejectedDraftChange] = {}
    for field, value in values.items():
        if allowed_fields is not None and field not in allowed_fields:
            continue
        if value is None and field in DraftPatch.model_fields:
            continue
        try:
            candidate = DraftPatch.model_validate({field: value}, strict=True)
            if field == "delivery_date":
                normalize_calendar_date(candidate.delivery_date, settings.rfx_business_timezone)
            elif field == "response_deadline":
                normalize_datetime_utc(
                    candidate.response_deadline,
                    settings.rfx_business_timezone,
                    settings.rfx_date_only_deadline_hour,
                )
            elif field == "base_currency":
                candidate.base_currency = normalize_base_currency(candidate.base_currency)
            elif field == "line_items":
                lines = candidate.line_items or []
                require_unique_skus(line.line_code for line in lines)
                for line in lines:
                    try:
                        parse_requested_quantity(line.requested_quantity)
                    except ValueError as error:
                        raise ValueError(f"{line.line_code}: {error}") from error
            elif field == "questionnaire":
                questions = candidate.questionnaire or []
                if len({question.question_code for question in questions}) != len(questions):
                    raise ValueError("Question codes must be unique within the update.")
        except ValidationError as error:
            problems = error.errors(include_input=False, include_context=False, include_url=False)
            reason = " ".join(
                f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}."
                for problem in problems[:8]
            )
            rejected[field] = rejected_change(field, reason)
        except ValueError as error:
            rejected[field] = rejected_change(field, str(error))
        else:
            accepted[field] = candidate.model_dump(exclude_unset=True)[field]
    return accepted, rejected
