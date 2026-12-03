import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import PurePath
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select

from app.config import Settings
from app.document_extraction import (
    EXCEL_PROMPT_VERSION, PDF_PROMPT_VERSION, DOCX_PROMPT_VERSION, IMAGE_PROMPT_VERSION, PARSER_VERSION, PROMPT_VERSION, SUPPORTED_FORMATS, ExtractionFailure, OpenAIExtractionProvider,
    check_evidence, parse_source, enforce_source_backed_line_identity, enforce_document_role,
)
from app.excel_extraction import EXCEL_PARSER_VERSION
from app.pdf_extraction import PDF_PARSER_VERSION
from app.extraction_schema import SCHEMA_VERSION, DocumentExtraction, ExtractionIssue, FieldEvidence, PhysicalFormat
from app.models import ExtractionRun, ExtractionSourceRun, MailboxDocument, MailboxMessage, RFxVersion, SourcingEvent, Submission, utc_now
from app.rfx_versions import record_audit, version_lines, version_questions
from app.supplier_documents import DocumentStore
from app.supplier_intake import extraction_handoff
from app.turn_worker import claim_owner, owner_is_running


router = APIRouter(prefix="/api/distribution/events", tags=["document-extraction"])
logger = logging.getLogger("sourceiq.extraction")
JobState = Literal["queued", "processing", "extracted", "partially_extracted", "failed"]
LEASE = timedelta(minutes=5)
QUEUE_LEASE = timedelta(minutes=50)
FORMATS = {".xlsx": "xlsx", ".csv": "csv", ".pdf": "pdf", ".docx": "docx", ".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".txt": "text"}


@dataclass(frozen=True)
class Source:
    id: UUID
    name: str
    sha256: str
    physical_format: PhysicalFormat
    size: int
    role: str = "supplier_response"
    body: bytes | None = None
    message_reference: str | None = None


class ExtractionActivity(BaseModel):
    id: UUID
    status: JobState
    source_id: UUID
    source_sha256: str
    physical_format: PhysicalFormat
    model: str | None
    parser_version: str
    schema_version: str
    prompt_version: str
    queued_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    predecessor_run_id: UUID | None
    failure_category: str | None
    diagnostic: str | None
    completed_batches: int | None = None
    total_batches: int | None = None


class ExtractionPreview(BaseModel):
    run_id: UUID
    extraction: DocumentExtraction | None
    evidence: list[FieldEvidence]
    issues: list[ExtractionIssue]
    pdf_pages: list[dict] = []
    image_metadata: list[dict] = Field(default_factory=list)


class SourceActivity(BaseModel):
    id: UUID
    name: str
    sha256: str
    physical_format: PhysicalFormat
    role: str
    supported: bool
    status: JobState | Literal["received"]
    history: list[ExtractionActivity]
    preview: ExtractionPreview | None


class ResponseActivity(BaseModel):
    response_id: UUID
    event_id: UUID
    supplier_id: UUID
    version_id: UUID
    version_number: int
    revision: int
    status: str
    sources: list[SourceActivity]
    cross_document_variances: list[dict] = Field(default_factory=list)


class StartExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: UUID | None = None
    predecessor_run_id: UUID | None = None


def _write(session: Session) -> None:
    if session.get_bind().dialect.name == "sqlite":
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")


def _response_sources(session: Session, event_id: UUID, response_id: UUID):
    event = session.get(SourcingEvent, event_id)
    if not event:
        raise HTTPException(404, "Sourcing event not found.")
    handoff = extraction_handoff(session, event, response_id)
    version = session.get(RFxVersion, handoff.version_id)
    message = session.exec(select(MailboxMessage).where(MailboxMessage.submission_id == response_id)).one()
    if (message.direction != "inbound" or message.version_id != handoff.version_id or message.vendor_id != handoff.supplier_id
            or version.event_id != event_id or version.published_at is None):
        raise HTTPException(409, "This response is missing a consistent supplier and published RFx association.")
    originals = {(doc.id, doc.sha256, doc.size_bytes) for doc in session.exec(select(MailboxDocument)
                 .where(MailboxDocument.message_id == message.id))}
    if originals != {(doc.id, doc.sha256, doc.size_bytes) for doc in handoff.documents}:
        raise HTTPException(409, "The associated response documents do not match the immutable mailbox originals.")
    sources = [Source(doc.id, doc.original_filename, doc.sha256, FORMATS.get(PurePath(doc.original_filename).suffix.lower(), "other"),
                      doc.size_bytes, doc.role) for doc in handoff.documents]
    if message.body.strip():
        body = message.body.encode("utf-8")
        sources.insert(0, Source(message.id, "Original email body", sha256(body).hexdigest(), "email_body",
                                 len(body), "email_body", body, message.source_message_id or str(message.id)))
    return handoff, sources


def _rows(session: Session, response_id: UUID):
    return list(session.exec(select(ExtractionRun, ExtractionSourceRun)
                .join(ExtractionSourceRun, ExtractionSourceRun.run_id == ExtractionRun.id)
                .where(ExtractionRun.submission_id == response_id)
                .order_by(ExtractionSourceRun.queued_at.desc(), ExtractionRun.id.desc())))


def _group(rows):
    grouped = {}
    for run, detail in rows:
        grouped.setdefault(detail.source_id, []).append((run, detail))
    return grouped


def _update_submission(session: Session, response_id: UUID, sources: list[Source]) -> str:
    groups = _group(_rows(session, response_id))
    states = [groups[source.id][0][0].status if source.id in groups else "received" for source in sources]
    if "processing" in states:
        status = "processing"
    elif "queued" in states:
        status = "queued"
    elif states and all(state == "extracted" for state in states):
        status = "extracted"
    elif any(state in {"extracted", "partially_extracted"} for state in states):
        status = "partially_extracted"
    elif "failed" in states:
        status = "failed"
    else:
        status = "awaiting_extraction"
    submission = session.get(Submission, response_id)
    submission.status = status
    session.add(submission)
    return status


def _recover(session: Session, event_id: UUID, rows) -> bool:
    recovered = False
    now = utc_now()
    for run, detail in rows:
        lease = QUEUE_LEASE if run.status == "queued" else LEASE
        if detail.owner and (now - (detail.progressed_at or run.started_at) >= lease or not owner_is_running(detail.owner)):
            run.status, run.failure_category = "failed", "interrupted"
            run.safe_diagnostic = "Processing was interrupted. Retry this source to create a new attempt."
            run.completed_at, detail.owner = now, None
            detail.issues_json = json.dumps([{"code": "processing_limitation", "field_path": None, "message": run.safe_diagnostic}])
            record_audit(session, event_id, "extraction_run", run.id, "extraction_interrupted", after={"source_id": detail.source_id})
            recovered = True
    return recovered


def _activity(run: ExtractionRun, detail: ExtractionSourceRun) -> ExtractionActivity:
    return ExtractionActivity(id=run.id, status=run.status, source_id=detail.source_id, source_sha256=detail.source_sha256,
        physical_format=detail.physical_format, model=run.model_identifier or None, parser_version=run.parser_version,
        schema_version=detail.schema_version, prompt_version=detail.prompt_version, queued_at=detail.queued_at,
        started_at=run.started_at if run.status != "queued" else None, completed_at=run.completed_at,
        predecessor_run_id=detail.predecessor_run_id, failure_category=run.failure_category, diagnostic=run.safe_diagnostic,
        completed_batches=detail.completed_batches, total_batches=detail.total_batches)


def _preview(run: ExtractionRun, detail: ExtractionSourceRun) -> ExtractionPreview:
    parsed = json.loads(detail.parsed_json) if detail.parsed_json else {}
    return ExtractionPreview(run_id=run.id, extraction=DocumentExtraction.model_validate_json(detail.extraction_json) if detail.extraction_json else None,
        evidence=json.loads(detail.evidence_json), issues=json.loads(detail.issues_json), pdf_pages=parsed.get("pdf_pages", []),
        image_metadata=parsed.get("image_metadata", []))


def _cross_document_variances(sources: list[SourceActivity]) -> list[dict]:
    observations: dict[str, list[dict]] = {}
    shared_terms = {"payment", "freight_status", "freight_amount", "taxes_and_duties", "delivery",
                    "delivery_locations", "validity", "warranty_or_replacement"}
    for source in sources:
        extraction = source.preview.extraction if source.preview else None
        if not extraction:
            continue
        terms = extraction.commercial_terms
        if terms:
            for field in shared_terms:
                fact = getattr(terms, field)
                if fact and fact.status in {"stated", "conflicting"} and fact.raw_value:
                    observations.setdefault(f"commercial_terms.{field}", []).append({
                        "source_id": str(source.id), "source_name": source.name, "value": fact.raw_value})
        for line in extraction.lines:
            identity = next((fact for fact in (line.supplier_item_code, line.referenced_buyer_sku)
                             if fact and fact.status == "stated" and fact.raw_value), None)
            if not identity or identity.status != "stated" or not identity.raw_value:
                continue
            for field in ("quoted_price", "original_currency", "original_pricing_unit", "pricing_basis_quantity", "pricing_basis_unit"):
                fact = getattr(line, field)
                if fact and fact.status in {"stated", "conflicting"} and fact.raw_value:
                    observations.setdefault(f"line.{identity.raw_value}.{field}", []).append({
                        "source_id": str(source.id), "source_name": source.name, "value": fact.raw_value})
    differences = []
    for field, rows in observations.items():
        distinct = {" ".join(row["value"].casefold().split()) for row in rows}
        if len(rows) > 1 and len(distinct) > 1:
            differences.append({"field": field, "status": "review_required", "observations": rows,
                "message": "Source documents contain different stated values. Applicability and precedence are unresolved."})
    return differences


@router.get("/{event_id}/responses/{response_id}/extraction", response_model=ResponseActivity)
def extraction_activity(event_id: UUID, response_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        _write(session)
        handoff, sources = _response_sources(session, event_id, response_id)
        rows = _rows(session, response_id)
        recovered = _recover(session, event_id, rows)
        status = _update_submission(session, response_id, sources) if recovered else handoff.processing_state
        history = _group(rows)
        activity = []
        for source in sources:
            attempts = history.get(source.id, [])
            preview = next(((run, detail) for run, detail in attempts if detail.extraction_json), None)
            if not preview and attempts and attempts[0][0].status == "failed":
                preview = attempts[0]
            activity.append(SourceActivity(id=source.id, name=source.name, sha256=source.sha256,
                physical_format=source.physical_format, role=source.role, supported=source.physical_format in SUPPORTED_FORMATS,
                status=attempts[0][0].status if attempts else "received", history=[_activity(*row) for row in attempts[:15]],
                preview=_preview(*preview) if preview else None))
        result = ResponseActivity(response_id=handoff.response_id, event_id=event_id, supplier_id=handoff.supplier_id,
            version_id=handoff.version_id, version_number=handoff.version_number, revision=handoff.revision,
            status=status, sources=activity, cross_document_variances=_cross_document_variances(activity))
        if recovered:
            session.commit()
        return result


@router.post("/{event_id}/responses/{response_id}/extraction", status_code=202, response_model=list[ExtractionActivity])
def queue_extraction(event_id: UUID, response_id: UUID, payload: StartExtraction, request: Request, tasks: BackgroundTasks):
    settings = request.app.state.settings
    engine = request.app.state.engine
    model = settings.extraction_openai_model or settings.openai_model or ""
    with Session(engine) as session:
        _write(session)
        _, sources = _response_sources(session, event_id, response_id)
        selected = [source for source in sources if source.id == payload.source_id] if payload.source_id else [
            source for source in sources if source.physical_format in SUPPORTED_FORMATS]
        if not selected:
            raise HTTPException(404 if payload.source_id else 422, "No applicable sources were found for this supplier response.")
        if payload.predecessor_run_id and not payload.source_id:
            raise HTTPException(422, "Select the specific source before retrying or reprocessing it.")
        rows = _rows(session, response_id)
        _recover(session, event_id, rows)
        existing = _group(rows)
        result, scheduled = [], []
        for source in selected:
            parser, prompt = ((EXCEL_PARSER_VERSION, EXCEL_PROMPT_VERSION) if source.physical_format == "xlsx" else
                              (PDF_PARSER_VERSION, PDF_PROMPT_VERSION) if source.physical_format == "pdf" else
                              ("docx.2", DOCX_PROMPT_VERSION) if source.physical_format == "docx" else
                              ("image.2", IMAGE_PROMPT_VERSION) if source.physical_format in {"jpeg", "png"} else
                              (PARSER_VERSION, PROMPT_VERSION))
            config = sha256(json.dumps([model, SCHEMA_VERSION, prompt, parser]).encode()).hexdigest()
            history = existing.get(source.id, [])
            predecessor = payload.predecessor_run_id
            if predecessor and not any(run.id == predecessor for run, _ in history):
                raise HTTPException(404, "The selected extraction attempt does not belong to this source.")
            reused = next(((run, data) for run, data in history if data.owner or (
                data.config_sha256 == config and (not predecessor or data.predecessor_run_id == predecessor))), None)
            if reused:
                result.append(_activity(*reused))
                continue
            if predecessor and predecessor != history[0][0].id:
                raise HTTPException(409, "Refresh the extraction activity and retry the latest run.")
            owner = claim_owner()
            run = ExtractionRun(submission_id=response_id, status="queued", parser_version=parser,
                                model_identifier=model, prompt_schema_version=f"{prompt}/{SCHEMA_VERSION}")
            detail = ExtractionSourceRun(run_id=run.id, submission_id=response_id, source_id=source.id, source_sha256=source.sha256,
                physical_format=source.physical_format, config_sha256=config, schema_version=SCHEMA_VERSION, prompt_version=prompt,
                owner=owner, predecessor_run_id=predecessor or (history[0][0].id if history else None))
            session.add(run)
            session.flush()
            session.add(detail)
            record_audit(session, event_id, "extraction_run", run.id, "extraction_queued", after={"source_id": source.id})
            result.append(_activity(run, detail))
            scheduled.append((run.id, owner))
        _update_submission(session, response_id, sources)
        session.commit()
    if scheduled:
        tasks.add_task(_run_batch, engine, settings, event_id, response_id, scheduled)
    return result


def _run_batch(engine, settings: Settings, event_id: UUID, response_id: UUID, jobs: list[tuple[UUID, str]]) -> None:
    for run_id, owner in jobs:
        try:
            _run_job(engine, settings, event_id, response_id, run_id, owner)
        except SQLAlchemyError:
            logger.exception("Could not persist an extraction attempt for run %s", run_id)


def _update_progress(engine, run_id: UUID, owner: str, completed: int, total: int) -> None:
    with Session(engine) as session:
        _write(session)
        detail = session.get(ExtractionSourceRun, run_id)
        if detail is None or detail.owner != owner:
            raise ExtractionFailure("interrupted", "This extraction run is no longer active. Refresh the response before retrying.")
        detail.progressed_at, detail.completed_batches, detail.total_batches = utc_now(), completed, total
        session.commit()


def _run_job(engine, settings: Settings, event_id: UUID, response_id: UUID, run_id: UUID, owner: str) -> None:
    with Session(engine) as session:
        _write(session)
        detail = session.get(ExtractionSourceRun, run_id)
        run = session.get(ExtractionRun, run_id)
        if not detail or not run or detail.owner != owner or run.status != "queued":
            return
        handoff, sources = _response_sources(session, event_id, response_id)
        source = next((source for source in sources if source.id == detail.source_id and source.sha256 == detail.source_sha256), None)
        rfx_context = {}
        email_context = {}
        if source:
            version = session.get(RFxVersion, handoff.version_id)
            event = session.get(SourcingEvent, event_id)
            rfx_context = {"reference": str(event_id), "version": handoff.version_number,
                "category": version.snapshot_category, "title": event.title[:200],
                "document_role": source.role,
                "requested_items": [{"code": line.line_code, "description": line.description[:180]}
                                    for line in version_lines(session, version.id)[:120]],
                "published_questionnaire": [{"code": question.question_code, "question": question.prompt[:300],
                    "mandatory": question.mandatory, "evidence_required": question.evidence_required}
                    for question in version_questions(session, version.id)[:80]]}
            message = session.exec(select(MailboxMessage).where(MailboxMessage.submission_id == response_id)).one()
            documents = list(session.exec(select(MailboxDocument).where(MailboxDocument.message_id == message.id)))
            email_context = {"message_id": message.source_message_id or str(message.id), "sender": message.sender,
                "recipient": message.recipient, "subject": message.subject, "received_at": message.created_at.isoformat(),
                "response_revision": handoff.revision, "supersedes_response_id": str(handoff.supersedes_response_id) if handoff.supersedes_response_id else None,
                "attachments": [{"document_id": str(doc.id), "filename": doc.original_filename,
                    "sha256": doc.sha256, "role": doc.role} for doc in documents]}
        run.status, run.started_at = "processing", utc_now()
        _update_submission(session, response_id, sources)
        session.commit()

    parsed, extracted, evidence, issues, attempts = None, None, [], [], []
    actual_model, category, diagnostic = None, None, None
    try:
        if source is None:
            raise ExtractionFailure("source_changed", "The original no longer matches this attempt. Refresh the response before retrying.")
        content = (source.body if source.body is not None else DocumentStore(settings).read(source.sha256, source.size)
                   if source.physical_format in SUPPORTED_FORMATS else b"")
        parsed = parse_source(source.physical_format, content, source.message_reference)
        issues = parsed.issues
        if not parsed.segments:
            raise ExtractionFailure(issues[0].code, issues[0].message)
        provider = OpenAIExtractionProvider(settings)
        if source.physical_format == "xlsx":
            answer = provider.extract_excel(parsed, rfx_context,
                                            lambda completed, total: _update_progress(engine, run_id, owner, completed, total))
        elif source.physical_format == "pdf":
            answer = provider.extract_pdf(parsed, content, rfx_context,
                                          lambda completed, total: _update_progress(engine, run_id, owner, completed, total))
        elif source.physical_format == "docx":
            answer = provider.extract_docx(parsed, {"issued_rfx": rfx_context, "response_email": email_context,
                "document_filename": source.name, "document_role": source.role},
                lambda completed, total: _update_progress(engine, run_id, owner, completed, total))
        elif source.physical_format in {"jpeg", "png"}:
            answer = provider.extract_image(parsed, content, {"issued_rfx": rfx_context, "response_email": email_context,
                "document_role": source.role})
        else:
            answer = provider.extract_contextual(parsed, {"issued_rfx": rfx_context,
                "response_email": email_context if source.physical_format == "email_body" else None,
                "document_filename": source.name, "document_role": source.role})
        extracted, actual_model, attempts = answer.data, answer.model, answer.attempts
        enforce_source_backed_line_identity(parsed, extracted)
        enforce_document_role(source.role, extracted)
        evidence, issues = check_evidence(str(source.id), parsed, extracted)
    except HTTPException as error:
        category, diagnostic = "source_unavailable", str(error.detail)
    except ExtractionFailure as error:
        category, diagnostic, attempts = error.category, str(error), error.attempts
    except Exception as error:
        logger.error("Unexpected extraction failure for run %s (%s)", run_id, type(error).__name__)
        category, diagnostic = "processing_error", "Extraction could not be completed. Retry this source."
    if diagnostic and not any(issue.message == diagnostic for issue in issues):
        issues.append(ExtractionIssue(code="processing_limitation", field_path=None, message=diagnostic))

    with Session(engine) as session:
        _write(session)
        detail = session.get(ExtractionSourceRun, run_id)
        run = session.get(ExtractionRun, run_id)
        if not detail or not run or detail.owner != owner or run.status != "processing":
            return
        run.status = "failed" if category else "partially_extracted" if issues else "extracted"
        run.failure_category, run.safe_diagnostic, run.completed_at = category, diagnostic, utc_now()
        if actual_model:
            run.model_identifier = actual_model
        detail.owner = None
        detail.parsed_json = parsed.model_dump_json() if parsed else None
        detail.raw_attempts_json = json.dumps(attempts)
        detail.extraction_json = extracted.model_dump_json() if extracted and not category else None
        detail.evidence_json = json.dumps([link.model_dump(mode="json") for link in evidence])
        detail.issues_json = json.dumps([issue.model_dump() for issue in issues])
        _update_submission(session, response_id, sources)
        record_audit(session, event_id, "extraction_run", run.id, "extraction_finished",
                     after={"source_id": detail.source_id, "status": run.status, "failure_category": category})
        session.commit()
