import json
import logging
import re
from decimal import Decimal, InvalidOperation
from io import BytesIO
from zipfile import BadZipFile
from typing import Any
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from openai import APIConnectionError, APIStatusError, OpenAI
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, ConfigDict, Field as PydanticField, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select

from app.config import Settings
from app.datetime_utils import (
    DEFAULT_BUSINESS_TIMEZONE,
    DEFAULT_DEADLINE_HOUR,
    is_date_only,
    normalize_calendar_date,
    normalize_datetime_utc,
)
from app.models import (
    QuestionnaireQuestion,
    RFxConversation,
    RFxConversationMessage,
    RFxLine,
    RFxVersion,
    SourcingEvent,
    utc_now,
)

logger = logging.getLogger("sourceiq.copilot")
router = APIRouter(prefix="/api/rfx/conversations", tags=["rfx-copilot"])


class DraftLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_code: str = PydanticField(min_length=1, max_length=32)
    description: str = PydanticField(min_length=1, max_length=500)
    specifications: str = PydanticField(default="", max_length=2000)
    requested_quantity: str | None = None
    requested_uom: str | None = PydanticField(default=None, max_length=40)
    delivery_requirement: str | None = PydanticField(default=None, max_length=500)


class DraftQuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_code: str = PydanticField(min_length=1, max_length=24)
    prompt: str = PydanticField(min_length=1, max_length=1200)
    answer_type: str = PydanticField(default="text", max_length=32)
    mandatory: bool = False


class DraftPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    objective: str | None = None
    delivery_location: str | None = None
    delivery_date: str | None = None
    response_deadline: str | None = None
    base_currency: str | None = None
    commercial_terms: str | None = None
    line_items: list[DraftLineInput] | None = None
    questionnaire: list[DraftQuestionInput] | None = None


class BuyerMessage(BaseModel):
    message: str = PydanticField(min_length=1, max_length=12000)


class ApproveAssumption(BaseModel):
    field_key: str = PydanticField(min_length=1, max_length=200)


class PublishConfirmation(BaseModel):
    confirm: bool


class ProposedAssumption(BaseModel):
    field: str = PydanticField(min_length=1, max_length=200)
    value: str = PydanticField(max_length=1000)
    reason: str = PydanticField(max_length=1000)


class CopilotTurnResult(BaseModel):
    message: str
    clarifying_questions: list[str]
    assumptions: list[ProposedAssumption]


LINE_SCHEMA = {
    "type": "object",
    "properties": {
        "line_code": {"type": "string"},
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
        "question_code": {"type": "string"},
        "prompt": {"type": "string"},
        "answer_type": {"type": "string"},
        "mandatory": {"type": "boolean"},
    },
    "required": ["question_code", "prompt", "answer_type", "mandatory"],
    "additionalProperties": False,
}
PATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": ["string", "null"]},
        "objective": {"type": ["string", "null"]},
        "delivery_location": {"type": ["string", "null"]},
        "delivery_date": {"type": ["string", "null"]},
        "response_deadline": {"type": ["string", "null"]},
        "base_currency": {"type": ["string", "null"]},
        "commercial_terms": {"type": ["string", "null"]},
        "line_items": {"type": ["array", "null"], "items": LINE_SCHEMA},
        "questionnaire": {"type": ["array", "null"], "items": QUESTION_SCHEMA},
    },
    "required": [
        "title",
        "objective",
        "delivery_location",
        "delivery_date",
        "response_deadline",
        "base_currency",
        "commercial_terms",
        "line_items",
        "questionnaire",
    ],
    "additionalProperties": False,
}
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "clarifying_questions": {"type": "array", "items": {"type": "string"}},
        "assumptions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field": {"type": "string"},
                    "value": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["field", "value", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["message", "clarifying_questions", "assumptions"],
    "additionalProperties": False,
}

TOOLS = [
    {
        "type": "function",
        "name": "update_rfx_draft",
        "description": (
            "Apply concrete buyer requirements to the editable RFx draft. Leave "
            "unknown quantities and specifications null or empty. Do not invent them. "
            "Line items and questions are upserted by their stable code; omitted existing "
            "items are preserved."
        ),
        "strict": True,
        "parameters": PATCH_SCHEMA,
    }
]

SYSTEM_PROMPT = """You are the SourceIQ RFx co-pilot. Help the buyer create and revise an RFx through conversation.
Use the update_rfx_draft function whenever the buyer gives a requirement that should change the draft, including a new line item, questionnaire, or commercial term. Do not claim a change was saved unless the function succeeds.
When changing line items or questionnaire questions, include only items being added or changed; the backend preserves omitted existing items. Item codes identify records; do not make up buyer-facing requirements.
Treat only explicit buyer statements and the existing draft as facts. Never invent or fill in critical quantities, technical specifications, delivery dates, or terms. Leave unknown fields null/empty and ask clear follow-up questions.
Any AI-suggested value is only a proposal and must be listed as an unconfirmed assumption in your structured reply. Never say an assumption is approved. Do not create a scripted answer when the model cannot determine the request.
Use questionnaire questions relevant to the specific sourcing event. Respond briefly and naturally. All tool values must be supported by the buyer's messages or explicitly be a proposal; this backend marks unsupported generated values as unconfirmed."""


def _client(settings: Settings) -> OpenAI:
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=503,
            detail="OpenAI is not configured. Set OPENAI_API_KEY in the repository-root .env file.",
        )
    if not settings.openai_model:
        raise HTTPException(
            status_code=503,
            detail="OpenAI is not configured. Set OPENAI_MODEL in the repository-root .env file.",
        )
    return OpenAI(api_key=settings.openai_api_key.get_secret_value())


def _get_draft(session: Session, conversation_id: UUID):
    conversation = session.get(RFxConversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="RFx conversation not found.")
    event = session.get(SourcingEvent, conversation.event_id)
    version = session.get(RFxVersion, conversation.version_id)
    if event is None or version is None:
        raise HTTPException(status_code=404, detail="RFx draft not found.")
    if version.status != "draft":
        raise HTTPException(status_code=409, detail="This RFx version has already been published.")
    return conversation, event, version


def _draft_state(
    session: Session,
    conversation: RFxConversation,
    business_timezone: str = DEFAULT_BUSINESS_TIMEZONE,
) -> dict[str, Any]:
    event = session.get(SourcingEvent, conversation.event_id)
    version = session.get(RFxVersion, conversation.version_id)
    lines = session.exec(
        select(RFxLine).where(RFxLine.version_id == conversation.version_id).order_by(RFxLine.line_code)
    ).all()
    questions = session.exec(
        select(QuestionnaireQuestion)
        .where(QuestionnaireQuestion.version_id == conversation.version_id)
        .order_by(QuestionnaireQuestion.display_order)
    ).all()
    messages = session.exec(
        select(RFxConversationMessage)
        .where(RFxConversationMessage.conversation_id == conversation.id)
        .order_by(RFxConversationMessage.created_at)
    ).all()
    provenance = json.loads(version.field_provenance_json or "{}")
    return {
        "conversation_id": str(conversation.id),
        "business_timezone": business_timezone,
        "event": {
            "id": str(event.id),
            "title": event.title,
            "objective": event.objective,
            "delivery_location": event.delivery_location,
        },
        "version": {
            "id": str(version.id),
            "version_number": version.version_number,
            "status": version.status,
            "delivery_date": version.delivery_date.isoformat() if version.delivery_date else None,
            "response_deadline": (
                version.response_deadline.isoformat() if version.response_deadline else None
            ),
            "base_currency": version.base_currency,
            "commercial_terms": version.commercial_terms,
        },
        "line_items": [
            {
                "line_code": line.line_code,
                "description": line.description,
                "specifications": json.loads(line.specifications_json).get("requirements_text", ""),
                "requested_quantity": (
                    str(line.requested_quantity) if line.requested_quantity is not None else None
                ),
                "requested_uom": line.requested_uom,
                "delivery_requirement": line.delivery_requirement,
            }
            for line in lines
        ],
        "questionnaire": [
            {
                "question_code": question.question_code,
                "prompt": question.prompt,
                "answer_type": question.answer_type,
                "mandatory": question.mandatory,
            }
            for question in questions
        ],
        "messages": [
            {"id": str(message.id), "role": message.role, "content": message.content}
            for message in messages
        ],
        "field_provenance": provenance,
        "pending_assumptions": [
            {"field_key": key, **value}
            for key, value in provenance.items()
            if value.get("source") == "proposed_assumption" and not value.get("confirmed", False)
        ],
        "missing_required_fields": _missing_required(event, version, lines),
    }


def _missing_required(event, version, lines) -> list[str]:
    missing: list[str] = []
    for label, value in (
        ("RFx title", event.title),
        ("sourcing objective", event.objective),
        ("delivery location", event.delivery_location),
        ("base currency", version.base_currency),
        ("response deadline", version.response_deadline),
        ("commercial terms", version.commercial_terms),
    ):
        if not value or not str(value).strip():
            missing.append(label)
    if not lines:
        missing.append("at least one line item")
    for line in lines:
        if line.requested_quantity is None or line.requested_quantity <= 0:
            missing.append(f"{line.line_code}: positive quantity")
        if not line.requested_uom:
            missing.append(f"{line.line_code}: unit of measure")
        specifications = json.loads(line.specifications_json or "{}")
        if not specifications.get("requirements_text", "").strip():
            missing.append(f"{line.line_code}: technical specifications")
    return missing


def _make_provenance(value: Any, source: str, message: str = "") -> dict[str, Any]:
    value_text = str(value)
    normalized_value = value_text.casefold().replace(",", "").strip()
    normalized_message = message.casefold().replace(",", "")
    is_explicit = bool(normalized_value) and bool(
        re.search(rf"(?<!\w){re.escape(normalized_value)}(?!\w)", normalized_message)
    )
    return {
        "source": "buyer_provided" if source == "buyer_provided" or is_explicit else "proposed_assumption",
        "confirmed": source == "buyer_provided" or is_explicit,
        "evidence": message if is_explicit else "",
        "value": value_text,
    }


def _database_error_code(error: SQLAlchemyError) -> str:
    original = getattr(error, "orig", None)
    code = getattr(original, "sqlite_errorname", None) or getattr(error, "code", None)
    return str(code)[:80] if code else "unavailable"


def _commit_or_raise(
    session: Session, stage: str, conversation_id: UUID | None = None
) -> None:
    try:
        session.commit()
    except SQLAlchemyError as error:
        session.rollback()
        logger.error(
            "RFx persistence failed; stage=%s conversation_id=%s error_type=%s database_code=%s",
            stage,
            str(conversation_id) if conversation_id else "unavailable",
            type(error).__name__,
            _database_error_code(error),
        )
        raise HTTPException(
            status_code=500, detail="RFx changes could not be saved. Please retry."
        ) from error


def _flush_or_raise(
    session: Session, stage: str, conversation_id: UUID | None = None
) -> None:
    try:
        session.flush()
    except SQLAlchemyError as error:
        session.rollback()
        logger.error(
            "RFx persistence failed; stage=%s conversation_id=%s error_type=%s database_code=%s",
            stage,
            str(conversation_id) if conversation_id else "unavailable",
            type(error).__name__,
            _database_error_code(error),
        )
        raise HTTPException(
            status_code=500, detail="RFx changes could not be saved. Please retry."
        ) from error


def _apply_patch(
    session: Session,
    conversation: RFxConversation,
    patch: DraftPatch,
    source: str,
    buyer_text: str = "",
    business_timezone: str = DEFAULT_BUSINESS_TIMEZONE,
    date_only_deadline_hour: int = DEFAULT_DEADLINE_HOUR,
) -> list[str]:
    _, event, version = _get_draft(session, conversation.id)
    provenance = json.loads(version.field_provenance_json or "{}")
    changed: list[str] = []
    event_fields = ("title", "objective", "delivery_location")
    version_fields = (
        "delivery_date",
        "response_deadline",
        "base_currency",
        "commercial_terms",
    )
    for field in event_fields:
        value = getattr(patch, field)
        if value is not None and value.strip() != getattr(event, field):
            setattr(event, field, value.strip())
            if field == "delivery_location":
                version.delivery_location = value.strip()
            provenance[field] = _make_provenance(value, source, buyer_text)
            changed.append(field)
    for field in version_fields:
        value = getattr(patch, field)
        if value is not None:
            supplied_value = value
            deadline_date_only = field == "response_deadline" and is_date_only(value)
            if field == "delivery_date":
                value = normalize_calendar_date(value, business_timezone)
            elif field == "response_deadline":
                value = normalize_datetime_utc(
                    value, business_timezone, date_only_deadline_hour
                )
            if value != getattr(version, field):
                setattr(version, field, value)
                if field in ("delivery_date", "response_deadline"):
                    setattr(event, field, value)
                provenance[field] = _make_provenance(
                    str(supplied_value), source, buyer_text
                )
                changed.append(field)
            if deadline_date_only:
                provenance["response_deadline_time"] = {
                    "source": "proposed_assumption",
                    "confirmed": False,
                    "value": (
                        f"{date_only_deadline_hour:02d}:00 {business_timezone}"
                    ),
                    "reason": (
                        "A date-only response deadline needs a time. "
                        f"{date_only_deadline_hour:02d}:00 {business_timezone} is the "
                        "proposed default and requires buyer confirmation."
                    ),
                }
            elif field == "response_deadline":
                provenance.pop("response_deadline_time", None)
    if patch.line_items is not None:
        existing = session.exec(select(RFxLine).where(RFxLine.version_id == version.id)).all()
        existing_by_code = {line.line_code: line for line in existing}
        line_items = list(patch.line_items)
        if source == "proposed_assumption":
            incoming_codes = {line.line_code for line in line_items}
            line_items.extend(
                DraftLineInput(
                    line_code=line.line_code,
                    description=line.description,
                    specifications=json.loads(line.specifications_json or "{}").get(
                        "requirements_text", ""
                    ),
                    requested_quantity=(
                        str(line.requested_quantity)
                        if line.requested_quantity is not None
                        else None
                    ),
                    requested_uom=line.requested_uom,
                    delivery_requirement=line.delivery_requirement,
                )
                for line in existing
                if line.line_code not in incoming_codes
            )
            for index, line in enumerate(line_items):
                old_line = existing_by_code.get(line.line_code)
                if old_line is not None:
                    old_specifications = json.loads(
                        old_line.specifications_json or "{}"
                    ).get("requirements_text", "")
                    line_items[index] = line.model_copy(
                        update={
                            "specifications": line.specifications or old_specifications,
                            "requested_quantity": (
                                line.requested_quantity
                                if line.requested_quantity is not None
                                else (
                                    str(old_line.requested_quantity)
                                    if old_line.requested_quantity is not None
                                    else None
                                )
                            ),
                            "requested_uom": line.requested_uom or old_line.requested_uom,
                            "delivery_requirement": (
                                line.delivery_requirement
                                or old_line.delivery_requirement
                            ),
                        }
                    )
        incoming_codes = {line.line_code for line in line_items}
        for line in existing:
            if line.line_code not in incoming_codes:
                session.delete(line)
                for key in list(provenance):
                    if key.startswith(f"line_items.{line.line_code}."):
                        del provenance[key]
        for line in line_items:
            quantity = None
            if line.requested_quantity is not None:
                quantity_text = line.requested_quantity.strip()
                if not re.fullmatch(
                    r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", quantity_text
                ):
                    raise ValueError(f"{line.line_code} quantity must be a positive number.")
                try:
                    quantity = Decimal(quantity_text.replace(",", ""))
                    if quantity <= 0:
                        raise ValueError
                except (InvalidOperation, ValueError) as error:
                    raise ValueError(f"{line.line_code} quantity must be greater than zero.") from error
            old_line = existing_by_code.get(line.line_code)
            old_values = {
                "line_code": old_line.line_code if old_line else None,
                "description": old_line.description if old_line else None,
                "specifications": (
                    json.loads(old_line.specifications_json or "{}").get("requirements_text", "")
                    if old_line
                    else None
                ),
                "requested_quantity": str(old_line.requested_quantity) if old_line and old_line.requested_quantity is not None else None,
                "requested_uom": old_line.requested_uom if old_line else None,
                "delivery_requirement": old_line.delivery_requirement if old_line else None,
            }
            if old_line is not None:
                old_line.description = line.description
                old_line.specifications_json = json.dumps(
                    {"requirements_text": line.specifications}, ensure_ascii=True
                )
                old_line.requested_quantity = quantity
                old_line.requested_uom = line.requested_uom or ""
                old_line.delivery_requirement = line.delivery_requirement or ""
                session.add(old_line)
            else:
                session.add(
                    RFxLine(
                        version_id=version.id,
                        line_code=line.line_code,
                        description=line.description,
                        specifications_json=json.dumps(
                            {"requirements_text": line.specifications}, ensure_ascii=True
                        ),
                        requested_quantity=quantity,
                        requested_uom=line.requested_uom or "",
                        delivery_requirement=line.delivery_requirement or "",
                    )
                )
            new_values = {
                **line.model_dump(),
                "requested_quantity": (
                    str(quantity) if quantity is not None else None
                ),
                "requested_uom": line.requested_uom or "",
                "delivery_requirement": line.delivery_requirement or "",
            }
            for key, value in new_values.items():
                field_key = f"line_items.{line.line_code}.{key}"
                if key == "requested_quantity" and old_line is not None and quantity is not None:
                    value_changed = old_line.requested_quantity != quantity
                else:
                    value_changed = value != old_values.get(key)
                if value is not None and value != "" and value_changed:
                    provenance[field_key] = _make_provenance(value, source, buyer_text)
                elif value is None or value == "":
                    provenance.pop(field_key, None)
        changed.append("line_items")
    if patch.questionnaire is not None:
        existing_questions = session.exec(
            select(QuestionnaireQuestion).where(
                QuestionnaireQuestion.version_id == version.id
            )
        ).all()
        existing_questions_by_code = {
            question.question_code: question for question in existing_questions
        }
        questionnaire = list(patch.questionnaire)
        if source == "proposed_assumption":
            incoming_question_codes = {question.question_code for question in questionnaire}
            questionnaire.extend(
                DraftQuestionInput(
                    question_code=question.question_code,
                    prompt=question.prompt,
                    answer_type=question.answer_type,
                    mandatory=question.mandatory,
                )
                for question in existing_questions
                if question.question_code not in incoming_question_codes
            )
        incoming_question_codes = {question.question_code for question in questionnaire}
        for question in existing_questions:
            if question.question_code not in incoming_question_codes:
                session.delete(question)
                provenance.pop(f"questionnaire.{question.question_code}", None)
        for index, question in enumerate(questionnaire):
            previous = existing_questions_by_code.get(question.question_code)
            prompt_changed = previous is None or previous.prompt != question.prompt
            if previous is not None:
                previous.prompt = question.prompt
                previous.answer_type = question.answer_type
                previous.mandatory = question.mandatory
                previous.display_order = index
                session.add(previous)
            else:
                session.add(
                    QuestionnaireQuestion(
                        version_id=version.id,
                        question_code=question.question_code,
                        prompt=question.prompt,
                        answer_type=question.answer_type,
                        mandatory=question.mandatory,
                        display_order=index,
                    )
                )
            if prompt_changed:
                provenance[f"questionnaire.{question.question_code}"] = _make_provenance(
                    question.prompt, source, buyer_text
                )
        changed.append("questionnaire")
    version.field_provenance_json = json.dumps(provenance, ensure_ascii=True)
    event.updated_at = utc_now()
    session.add(event)
    session.add(version)
    return changed


def _function_call_data(response) -> list[Any]:
    return [item for item in response.output if getattr(item, "type", None) == "function_call"]


def _call_model(
    settings: Settings,
    session: Session,
    conversation: RFxConversation,
    user_text: str,
) -> CopilotTurnResult:
    client = _client(settings)
    existing = session.exec(
        select(RFxConversationMessage)
        .where(RFxConversationMessage.conversation_id == conversation.id)
        .order_by(RFxConversationMessage.created_at)
    ).all()
    messages: list[dict[str, str]] = [
        {"role": message.role, "content": message.content}
        for message in existing
        if message.role in ("user", "assistant")
    ]
    buyer_context = "\n".join(
        message.content for message in existing if message.role == "user"
    )
    if not messages or messages[-1] != {"role": "user", "content": user_text}:
        messages.append({"role": "user", "content": user_text})
    draft = _draft_state(session, conversation, settings.rfx_business_timezone)
    prompt = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "system",
            "content": "Current persisted draft JSON (unknown values are null/empty): "
            + json.dumps(
                {
                    "event": draft["event"],
                    "version": draft["version"],
                    "line_items": draft["line_items"],
                    "questionnaire": draft["questionnaire"],
                },
                ensure_ascii=True,
            ),
        },
        *messages,
    ]
    try:
        response = client.responses.create(
            model=settings.openai_model,
            input=prompt,
            tools=TOOLS,
            tool_choice="auto",
            text={"format": {"type": "json_schema", "name": "copilot_reply", "strict": True, "schema": REPLY_SCHEMA}},
            max_output_tokens=1400,
        )
        for _ in range(4):
            calls = _function_call_data(response)
            if not calls:
                break
            tool_outputs = []
            for call in calls:
                if call.name != "update_rfx_draft":
                    raise ValueError("The model requested an unsupported draft operation.")
                payload = DraftPatch.model_validate_json(call.arguments)
                try:
                    changed = _apply_patch(
                        session,
                        conversation,
                        payload,
                        "proposed_assumption",
                        buyer_context,
                        settings.rfx_business_timezone,
                        settings.rfx_date_only_deadline_hour,
                    )
                except ValueError as error:
                    raise HTTPException(
                        status_code=502,
                        detail="The AI proposed an invalid RFx value. Your message is saved; please clarify the requirement.",
                    ) from error
                tool_outputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": call.call_id,
                        "output": json.dumps({"updated_fields": changed}),
                    }
                )
            session.flush()
            response = client.responses.create(
                model=settings.openai_model,
                input=[*prompt, *response.output, *tool_outputs],
                tools=TOOLS,
                tool_choice="auto",
                text={"format": {"type": "json_schema", "name": "copilot_reply", "strict": True, "schema": REPLY_SCHEMA}},
                max_output_tokens=1400,
            )
        else:
            raise ValueError("The co-pilot exceeded the safe draft-update limit.")
    except (APIStatusError, APIConnectionError) as error:
        logger.warning("OpenAI Responses API request failed: %s", error.__class__.__name__)
        raise HTTPException(
            status_code=502,
            detail="The AI request failed. Check model access and network connectivity, then try again.",
        ) from error
    except ValidationError as error:
        logger.warning("OpenAI returned invalid structured data: %s", error.__class__.__name__)
        raise HTTPException(
            status_code=502,
            detail="The AI response did not match the required draft schema. Your message is saved; please retry.",
        ) from error

    try:
        result = CopilotTurnResult.model_validate_json(response.output_text)
    except (ValidationError, ValueError) as error:
        raise HTTPException(
            status_code=502,
            detail="The AI response was incomplete or invalid. Your message is saved; please retry.",
        ) from error
    if result.assumptions:
        _, _, version = _get_draft(session, conversation.id)
        provenance = json.loads(version.field_provenance_json or "{}")
        for index, assumption in enumerate(result.assumptions):
            provenance[f"conversation.{index + 1}.{assumption.field}"] = {
                "source": "proposed_assumption",
                "confirmed": False,
                "value": assumption.value,
                "reason": assumption.reason,
            }
        version.field_provenance_json = json.dumps(provenance, ensure_ascii=True)
        session.add(version)
    return result


def _conversation_response(
    session: Session,
    conversation: RFxConversation,
    business_timezone: str = DEFAULT_BUSINESS_TIMEZONE,
) -> dict[str, Any]:
    return _draft_state(session, conversation, business_timezone)


@router.post("", status_code=201)
def create_conversation(request: Request):
    with Session(request.app.state.engine) as session:
        event = SourcingEvent(title="")
        session.add(event)
        _flush_or_raise(session, "create_event")
        version = RFxVersion(
            event_id=event.id, version_number=1, base_currency=""
        )
        session.add(version)
        _flush_or_raise(session, "create_version")
        conversation = RFxConversation(event_id=event.id, version_id=version.id)
        session.add(conversation)
        _commit_or_raise(session, "create_conversation")
        session.refresh(conversation)
        return _conversation_response(
            session, conversation, request.app.state.settings.rfx_business_timezone
        )


@router.get("/{conversation_id}")
def get_conversation(conversation_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        conversation = session.get(RFxConversation, conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="RFx conversation not found.")
        return _conversation_response(
            session, conversation, request.app.state.settings.rfx_business_timezone
        )


@router.post("/{conversation_id}/messages")
def send_message(conversation_id: UUID, payload: BuyerMessage, request: Request):
    with Session(request.app.state.engine) as session:
        conversation, _, version = _get_draft(session, conversation_id)
        buyer_message = RFxConversationMessage(
            conversation_id=conversation.id, role="user", content=payload.message.strip()
        )
        session.add(buyer_message)
        _commit_or_raise(session, "save_buyer_message", conversation.id)
        try:
            result = _call_model(
                request.app.state.settings,
                session,
                conversation,
                payload.message.strip(),
            )
            assistant_content = result.message
            if result.clarifying_questions:
                assistant_content += "\n\nTo continue:\n" + "\n".join(
                    f"- {question}" for question in result.clarifying_questions
                )
            assistant_message = RFxConversationMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=assistant_content,
            )
            session.add(assistant_message)
            conversation.updated_at = utc_now()
            session.add(conversation)
            _commit_or_raise(session, "process_message", conversation.id)
        except SQLAlchemyError as error:
            session.rollback()
            logger.error(
                "RFx persistence failed; stage=process_message conversation_id=%s error_type=%s database_code=%s",
                conversation.id,
                type(error).__name__,
                _database_error_code(error),
            )
            raise HTTPException(
                status_code=500,
                detail="The RFx draft could not be saved. Your buyer message remains saved; please retry.",
            ) from error
        except HTTPException:
            session.rollback()
            raise
        return {
            **_conversation_response(
                session, conversation, request.app.state.settings.rfx_business_timezone
            ),
            "latest_reply": {
                "message": result.message,
                "clarifying_questions": result.clarifying_questions,
            },
        }


@router.patch("/{conversation_id}/draft")
def edit_draft(conversation_id: UUID, patch: DraftPatch, request: Request):
    with Session(request.app.state.engine) as session:
        conversation, _, _ = _get_draft(session, conversation_id)
        try:
            settings = request.app.state.settings
            changed = _apply_patch(
                session,
                conversation,
                patch,
                "buyer_provided",
                "",
                settings.rfx_business_timezone,
                settings.rfx_date_only_deadline_hour,
            )
        except ValueError as error:
            session.rollback()
            raise HTTPException(status_code=422, detail=str(error)) from error
        except SQLAlchemyError as error:
            session.rollback()
            logger.error(
                "RFx persistence failed; stage=edit_draft conversation_id=%s error_type=%s database_code=%s",
                conversation.id,
                type(error).__name__,
                _database_error_code(error),
            )
            raise HTTPException(
                status_code=500, detail="RFx changes could not be saved. Please retry."
            ) from error
        _commit_or_raise(session, "edit_draft", conversation.id)
        return {
            **_conversation_response(
                session, conversation, request.app.state.settings.rfx_business_timezone
            ),
            "updated_fields": changed,
        }


@router.post("/{conversation_id}/assumptions/approve")
def approve_assumption(conversation_id: UUID, payload: ApproveAssumption, request: Request):
    with Session(request.app.state.engine) as session:
        conversation, _, version = _get_draft(session, conversation_id)
        provenance = json.loads(version.field_provenance_json or "{}")
        assumption = provenance.get(payload.field_key)
        if assumption is None or assumption.get("source") != "proposed_assumption":
            raise HTTPException(status_code=404, detail="Unconfirmed assumption not found.")
        assumption["source"] = "buyer_approved_assumption"
        assumption["confirmed"] = True
        provenance[payload.field_key] = assumption
        version.field_provenance_json = json.dumps(provenance, ensure_ascii=True)
        session.add(version)
        _commit_or_raise(session, "approve_assumption", conversation.id)
        return _conversation_response(
            session, conversation, request.app.state.settings.rfx_business_timezone
        )


@router.post("/{conversation_id}/import")
async def import_requirements_spreadsheet(
    conversation_id: UUID,
    request: Request,
    file: UploadFile = File(...),
):
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(status_code=415, detail="Upload an .xlsx requirement spreadsheet.")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Spreadsheet must be 10 MB or smaller.")
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        if sheet.max_row > 1000 or sheet.max_column > 100:
            workbook.close()
            raise HTTPException(
                status_code=422,
                detail="The spreadsheet must contain at most 1,000 rows and 100 columns.",
            )
        rows = [
            list(row)
            for row in sheet.iter_rows(
                max_row=sheet.max_row, max_col=sheet.max_column, values_only=True
            )
        ]
        workbook.close()
    except (InvalidFileException, OSError, ValueError, KeyError, BadZipFile) as error:
        raise HTTPException(status_code=422, detail="The uploaded workbook could not be read.") from error
    rows = [
        row
        for row in rows
        if any(value is not None and str(value).strip() for value in row)
    ]
    if len(rows) < 2:
        raise HTTPException(
            status_code=422,
            detail="The spreadsheet must contain a header row and at least one requirement.",
        )
    expected_line_count = len(rows) - 1
    if not rows or len(rows) > 1000:
        raise HTTPException(status_code=422, detail="The spreadsheet must contain 1–1,000 rows.")
    cell_values = json.dumps(
        [[str(value) if value is not None else None for value in row] for row in rows],
        ensure_ascii=True,
    )
    import_schema = {
        "type": "object",
        "properties": {
            "line_items": {"type": "array", "items": LINE_SCHEMA},
            "clarifying_questions": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["line_items", "clarifying_questions"],
        "additionalProperties": False,
    }
    with Session(request.app.state.engine) as session:
        conversation, _, _ = _get_draft(session, conversation_id)
        try:
            response = _client(request.app.state.settings).responses.create(
                model=request.app.state.settings.openai_model,
                input=[
                    {
                        "role": "system",
                        "content": (
                            "Map this buyer-uploaded spreadsheet to RFx line items. "
                            "The first non-empty row contains column headers; never return it as a line item. "
                            f"Return exactly one line item for each of the {expected_line_count} subsequent "
                            "non-empty data rows, without adding or omitting rows. "
                            "Return only values supported by cells. Do not infer missing "
                            "quantities or technical requirements. Leave unknown values null "
                            "or empty. Assign stable line codes if absent, using IMPORT-001 etc. "
                            "Each line's specifications should preserve the source text."
                        ),
                    },
                    {"role": "user", "content": cell_values},
                ],
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "requirement_spreadsheet",
                        "strict": True,
                        "schema": import_schema,
                    }
                },
                max_output_tokens=8000,
            )
        except (APIStatusError, APIConnectionError) as error:
            logger.warning("Spreadsheet interpretation failed: %s", error.__class__.__name__)
            raise HTTPException(status_code=502, detail="AI spreadsheet interpretation failed; try again.") from error
        try:
            result = json.loads(response.output_text)
            lines = [DraftLineInput.model_validate(item) for item in result["line_items"]]
            questions = [str(question) for question in result["clarifying_questions"]]
        except (ValueError, KeyError, TypeError, ValidationError) as error:
            raise HTTPException(status_code=502, detail="The spreadsheet interpretation was invalid.") from error
        if len(lines) != expected_line_count:
            raise HTTPException(
                status_code=502,
                detail=(
                    "The AI mapped a different number of requirements than the spreadsheet contains. "
                    "No lines were imported; review the workbook and retry."
                ),
            )
        patch = DraftPatch(line_items=lines)
        settings = request.app.state.settings
        _apply_patch(
            session,
            conversation,
            patch,
            "proposed_assumption",
            cell_values,
            settings.rfx_business_timezone,
            settings.rfx_date_only_deadline_hour,
        )
        _commit_or_raise(session, "import_requirements", conversation.id)
        return {
            **_conversation_response(
                session, conversation, request.app.state.settings.rfx_business_timezone
            ),
            "import_clarifying_questions": questions,
            "imported_filename": file.filename,
        }


@router.post("/{conversation_id}/publish")
def publish_rfx(conversation_id: UUID, payload: PublishConfirmation, request: Request):
    with Session(request.app.state.engine) as session:
        conversation, event, version = _get_draft(session, conversation_id)
        lines = session.exec(
            select(RFxLine).where(RFxLine.version_id == version.id)
        ).all()
        missing = _missing_required(event, version, lines)
        if missing:
            raise HTTPException(
                status_code=422,
                detail="Complete all required RFx fields before publishing: " + "; ".join(missing),
            )
        if not payload.confirm:
            raise HTTPException(status_code=422, detail="Explicit buyer confirmation is required.")
        provenance = json.loads(version.field_provenance_json or "{}")
        unconfirmed = [
            key
            for key, value in provenance.items()
            if value.get("source") == "proposed_assumption" and not value.get("confirmed", False)
        ]
        if unconfirmed:
            raise HTTPException(
                status_code=422,
                detail="Review or approve proposed assumptions before publishing: "
                + ", ".join(unconfirmed),
            )
        questions = session.exec(
            select(QuestionnaireQuestion).where(
                QuestionnaireQuestion.version_id == version.id
            )
        ).all()
        snapshot = RFxVersion(
            event_id=event.id,
            version_number=version.version_number + 1,
            status="published",
            base_currency=version.base_currency,
            delivery_location=version.delivery_location,
            delivery_date=version.delivery_date,
            response_deadline=version.response_deadline,
            commercial_basis=version.commercial_basis,
            commercial_terms=version.commercial_terms,
            field_provenance_json=version.field_provenance_json,
            published_at=utc_now(),
        )
        session.add(snapshot)
        _flush_or_raise(session, "create_published_snapshot", conversation.id)
        for line in lines:
            session.add(
                RFxLine(
                    version_id=snapshot.id,
                    line_code=line.line_code,
                    description=line.description,
                    specifications_json=line.specifications_json,
                    requested_quantity=line.requested_quantity,
                    requested_uom=line.requested_uom,
                    conversion_weight_kg=line.conversion_weight_kg,
                    delivery_requirement=line.delivery_requirement,
                )
            )
        for question in questions:
            session.add(
                QuestionnaireQuestion(
                    version_id=snapshot.id,
                    question_code=question.question_code,
                    prompt=question.prompt,
                    answer_type=question.answer_type,
                    mandatory=question.mandatory,
                    evidence_required=question.evidence_required,
                    evaluation_rule=question.evaluation_rule,
                    display_order=question.display_order,
                )
            )
        version.status = "superseded"
        event.status = "published"
        event.updated_at = utc_now()
        session.add(version)
        session.add(event)
        conversation.version_id = snapshot.id
        session.add(conversation)
        _commit_or_raise(session, "publish_rfx", conversation.id)
        return {
            **_conversation_response(
                session, conversation, request.app.state.settings.rfx_business_timezone
            ),
            "published_version": snapshot.version_number,
        }
