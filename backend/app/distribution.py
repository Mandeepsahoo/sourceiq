import logging
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select

from app.models import AuditEvent, Invitation, MailboxDocument, MailboxMessage, RFxConversation, RFxVersion, SourcingEvent, Submission, Vendor, utc_now
from app.rfx_rules import protected_fields
from app.rfx_versions import (DEMO_SEED_KEY, IssuedRequirements, IssuedVersion, disclosure_blockers, issued_requirements, issued_version,
                              latest_conversation, record_audit, require_safe_supplier_release, start_revision, version_summary)
from app.supplier_documents import DocumentStore, MAX_BODY_LENGTH, read_uploads
from app.supplier_intake import (DocumentRead, ExtractionResponse, IntakeResult, MessageDetail, MessageRead, ReceivedResponse,
                                 associate_response, documents_for, extraction_handoff, message_rows, persist_documents,
                                 prepare_manual_response, receive_response, vendor_for)
from app.supplier_mail import (PACKAGE_FILENAMES, SYNTHETIC_QUOTES, EmailProvider, SimulatedEmailProvider,
                               fixture_mismatch, fixture_response, invitation_package)


router = APIRouter(prefix="/api/distribution", tags=["rfx-distribution"])
logger = logging.getLogger("sourceiq.distribution")
provider: EmailProvider = SimulatedEmailProvider()


def _supplier_envelope(requirements: IssuedRequirements, vendor: Vendor):
    envelope = provider.invite(requirements, vendor)
    if protected_fields((("Invitation", envelope.subject), ("Invitation", envelope.body))):
        raise HTTPException(409, "The invitation text contains buyer-only information.")
    return envelope


class VendorRead(BaseModel):
    id: UUID
    vendor_code: str
    display_name: str
    city: str
    region: str
    active: bool


class InvitationSelection(BaseModel):
    vendor_ids: list[UUID] = Field(min_length=1, max_length=20)


class DispatchConfirmation(InvitationSelection):
    confirm_simulated_dispatch: Literal[True]


class RevisionRequest(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class DraftLink(BaseModel):
    event_id: UUID
    conversation_id: UUID


class InvitationPreview(BaseModel):
    vendor_id: UUID
    supplier: str
    sender: str
    recipient: str
    subject: str
    body: str
    filenames: list[str]


class InvitationTracker(BaseModel):
    id: UUID
    vendor_id: UUID
    supplier: str
    participation: str
    simulated_sent_at: datetime | None
    outbox_id: UUID | None
    response_count: int
    can_simulate: bool
    dispatch_attempts: int = 0
    dispatch_error: str | None = None


class DispatchFailure(BaseModel):
    vendor_id: UUID
    invitation_id: UUID
    reason: str


class DispatchResult(BaseModel):
    sent: int
    already_sent: int
    failures: list[DispatchFailure] = Field(default_factory=list)


class SimulationRequest(BaseModel):
    vendor_id: UUID | None = None


class ParticipationRequest(BaseModel):
    status: Literal["acknowledged", "declined", "awaiting_response"]


class AssociationRequest(BaseModel):
    version_id: UUID
    vendor_id: UUID
    predecessor_id: UUID | None = None


class VersionList(BaseModel):
    event_id: UUID
    title: str
    has_draft: bool
    versions: list[IssuedVersion]


class Workspace(BaseModel):
    requirements: IssuedRequirements
    fixture_issue: str | None
    invitations: list[InvitationTracker]
    messages: list[MessageRead]
    received_count: int
    unmatched_count: int
    late_count: int
    supplier_release_issue: str | None = None


class InboxPage(BaseModel):
    messages: list[MessageRead]
    total: int


@contextmanager
def _session(request: Request, *, write: bool = False):
    with Session(request.app.state.engine) as session:
        if session.get_bind().dialect.name == "sqlite":
            session.connection().exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        yield session
        if write:
            session.commit()


def _event(session: Session, event_id: UUID) -> SourcingEvent:
    event = session.get(SourcingEvent, event_id)
    if event is None:
        raise HTTPException(404, "Sourcing event not found.")
    return event


def _message(session: Session, event_id: UUID, message_id: UUID) -> MailboxMessage:
    message = session.get(MailboxMessage, message_id)
    if message is None or message.event_id != event_id:
        raise HTTPException(404, "Supplier message not found for this event.")
    return message


def _selected_vendors(session: Session, ids: list[UUID]) -> list[Vendor]:
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Select each supplier once.")
    vendors = [vendor_for(session, vendor_id) for vendor_id in ids]
    if any(not vendor.active for vendor in vendors):
        raise HTTPException(422, "Remove inactive suppliers before inviting them.")
    return vendors


def _dispatch_ready(version: RFxVersion) -> None:
    if version.status != "published":
        raise HTTPException(409, "Dispatch invitations from the current published version.")
    if version.response_deadline is None or version.response_deadline <= utc_now():
        raise HTTPException(409, "The published response deadline has passed or is missing. Publish a revision before dispatch.")


MESSAGE_ROWS = select(MailboxMessage, RFxVersion, Vendor, Submission)


@router.get("/vendors", response_model=list[VendorRead])
def list_vendors(request: Request):
    with _session(request) as session:
        return list(session.exec(select(Vendor).order_by(Vendor.display_name)))


@router.get("/inbox", response_model=InboxPage)
def inbox(request: Request, offset: Annotated[int, Query(ge=0)] = 0,
          limit: Annotated[int, Query(ge=1, le=100)] = 50):
    with _session(request) as session:
        condition = MailboxMessage.direction == "inbound"
        total = session.exec(select(func.count()).select_from(MailboxMessage).where(condition)).one()
        messages = message_rows(session, MESSAGE_ROWS.where(condition)
                                .order_by(MailboxMessage.created_at.desc(), MailboxMessage.id).offset(offset).limit(limit))
        return InboxPage(messages=messages, total=total)


@router.post("/demo/open", response_model=DraftLink)
def open_seeded_demo(request: Request):
    with _session(request, write=True) as session:
        event = session.exec(select(SourcingEvent).where(SourcingEvent.seed_key == DEMO_SEED_KEY)).first()
        if event is None:
            raise HTTPException(404, "The original synthetic demo is unavailable. Load the reference dataset or open an existing RFx.")
        conversation = latest_conversation(session, event.id)
        if conversation is None:
            version = session.exec(select(RFxVersion).where(RFxVersion.event_id == event.id)
                                   .order_by(RFxVersion.version_number.desc())).first()
            if version is None:
                raise HTTPException(404, "The synthetic demo has no RFx version.")
            conversation = RFxConversation(event_id=event.id, version_id=version.id)
            session.add(conversation)
        return DraftLink(event_id=event.id, conversation_id=conversation.id)


@router.get("/events/{event_id}/versions", response_model=VersionList)
def list_versions(event_id: UUID, request: Request):
    with _session(request) as session:
        event = _event(session, event_id)
        versions = list(session.exec(select(RFxVersion).where(RFxVersion.event_id == event_id)
                                     .order_by(RFxVersion.version_number.desc())))
        return VersionList(event_id=event.id, title=event.title, has_draft=any(version.status == "draft" for version in versions),
                           versions=[version_summary(version) for version in versions if version.published_at and version.snapshot_title is not None])


@router.post("/events/{event_id}/versions/{version_id}/revision", response_model=DraftLink, status_code=201)
def create_revision(event_id: UUID, version_id: UUID, payload: RevisionRequest, request: Request):
    with _session(request, write=True) as session:
        conversation = start_revision(session, _event(session, event_id), issued_version(session, event_id, version_id), payload.reason)
        return DraftLink(event_id=event_id, conversation_id=conversation.id)


@router.get("/events/{event_id}/versions/{version_id}", response_model=Workspace)
def workspace(event_id: UUID, version_id: UUID, request: Request):
    with _session(request) as session:
        version = issued_version(session, event_id, version_id)
        event = _event(session, event_id)
        requirements = issued_requirements(session, version)
        matching = MailboxMessage.version_id == version.id
        messages = message_rows(session, MESSAGE_ROWS.where(matching).order_by(MailboxMessage.created_at.desc(), MailboxMessage.id))
        incoming = [message for message in messages if message.direction == "inbound"]
        tracker = []
        invitations = session.exec(select(Invitation, Vendor).join(Vendor, Invitation.vendor_id == Vendor.id)
                                   .where(Invitation.version_id == version.id).order_by(Vendor.display_name))
        outbox = {message.vendor_id: message for message in messages if message.direction == "outbound"}
        for invitation, vendor in invitations:
            sent = outbox.get(vendor.id)
            tracker.append(InvitationTracker(id=invitation.id, vendor_id=vendor.id, supplier=vendor.display_name,
                participation=invitation.status, simulated_sent_at=sent.created_at if sent else None,
                outbox_id=sent.id if sent else None, response_count=sum(response.vendor_id == vendor.id for response in incoming),
                can_simulate=bool(sent and vendor.fictional and vendor.vendor_code in SYNTHETIC_QUOTES),
                dispatch_attempts=max(invitation.dispatch_attempts, int(sent is not None)), dispatch_error=invitation.dispatch_error))
        unsafe = disclosure_blockers(requirements)
        return Workspace(requirements=requirements, fixture_issue=fixture_mismatch(requirements, event.seed_key == DEMO_SEED_KEY),
                         invitations=tracker, messages=messages, received_count=len(incoming),
                         unmatched_count=sum(message.vendor_id is None for message in incoming), late_count=sum(message.late for message in incoming),
                         supplier_release_issue=("Supplier release is blocked. Move buyer-only information out of " + ", ".join(unsafe) + " in a revised RFx.") if unsafe else None)


@router.post("/events/{event_id}/versions/{version_id}/invitations/preview", response_model=list[InvitationPreview])
def preview(event_id: UUID, version_id: UUID, payload: InvitationSelection, request: Request):
    with _session(request) as session:
        version = issued_version(session, event_id, version_id)
        _dispatch_ready(version)
        requirements = issued_requirements(session, version)
        require_safe_supplier_release(requirements)
        previews = []
        for vendor in _selected_vendors(session, payload.vendor_ids):
            envelope = _supplier_envelope(requirements, vendor)
            previews.append(InvitationPreview(vendor_id=vendor.id, supplier=vendor.display_name,
                sender=envelope.sender, recipient=envelope.recipient, subject=envelope.subject,
                body=envelope.body, filenames=list(PACKAGE_FILENAMES)))
        return previews


@router.post("/events/{event_id}/versions/{version_id}/invitations/dispatch", response_model=DispatchResult, response_model_exclude_defaults=True)
def dispatch(event_id: UUID, version_id: UUID, payload: DispatchConfirmation, request: Request):
    with _session(request, write=True) as session:
        version = issued_version(session, event_id, version_id)
        requirements = issued_requirements(session, version)
        require_safe_supplier_release(requirements)
        vendors = _selected_vendors(session, payload.vendor_ids)
        previous = {message.vendor_id: message for message in session.exec(select(MailboxMessage)
                    .where(MailboxMessage.version_id == version.id, MailboxMessage.direction == "outbound"))}
        pending = [vendor for vendor in vendors if vendor.id not in previous]
        if not pending:
            return DispatchResult(sent=0, already_sent=len(vendors))
        _dispatch_ready(version)
        package = invitation_package(requirements)
        store = DocumentStore(request.app.state.settings)
        failures = []
        sent = 0
        for vendor in pending:
            invitation = session.exec(select(Invitation).where(Invitation.version_id == version.id, Invitation.vendor_id == vendor.id)).first()
            if invitation is None:
                invitation = Invitation(version_id=version.id, vendor_id=vendor.id)
                session.add(invitation)
            invitation.dispatch_attempts += 1
            session.flush()
            try:
                with session.begin_nested():
                    envelope = _supplier_envelope(requirements, vendor)
                    message = MailboxMessage(event_id=event_id, version_id=version.id, vendor_id=vendor.id,
                        invitation_id=invitation.id, direction="outbound", transport=provider.transport,
                        message_key=f"invitation-{invitation.id}", sender=envelope.sender, recipient=envelope.recipient,
                        subject=envelope.subject, body=envelope.body)
                    session.add(message)
                    session.flush()
                    persist_documents(session, store, message, package)
                    invitation.status = "awaiting_response"
                    invitation.dispatch_error = None
                    record_audit(session, event_id, "mailbox_message", message.id, "simulated_dispatch",
                                 after={"version_id": version.id, "vendor_id": vendor.id, "invitation_id": invitation.id,
                                        "attempt": invitation.dispatch_attempts, "package_sha256": [document.digest for document in package]})
                sent += 1
            except (HTTPException, SQLAlchemyError, OSError) as error:
                logger.warning("Simulated invitation failed for invitation %s (%s)", invitation.id, type(error).__name__)
                invitation.status = "dispatch_failed"
                invitation.dispatch_error = ("Invitation text contains buyer-only information. Review the published version."
                                             if isinstance(error, HTTPException) and error.status_code == 409
                                             else "Simulated dispatch could not be recorded. Retry this supplier.")
                record_audit(session, event_id, "invitation", invitation.id, "simulated_dispatch_failed",
                             after={"version_id": version.id, "vendor_id": vendor.id, "attempt": invitation.dispatch_attempts},
                             reason=invitation.dispatch_error)
                failures.append(DispatchFailure(vendor_id=vendor.id, invitation_id=invitation.id, reason=invitation.dispatch_error))
        return DispatchResult(sent=sent, already_sent=len(vendors) - len(pending), failures=failures)


@router.patch("/events/{event_id}/versions/{version_id}/invitations/{invitation_id}", status_code=204, response_class=Response)
def participation(event_id: UUID, version_id: UUID, invitation_id: UUID, payload: ParticipationRequest, request: Request):
    with _session(request, write=True) as session:
        version = issued_version(session, event_id, version_id)
        invitation = session.get(Invitation, invitation_id)
        if invitation is None or invitation.version_id != version.id:
            raise HTTPException(404, "Invitation not found for this version.")
        if invitation.status in {"received", "dispatch_failed", "draft"}:
            raise HTTPException(409, "Participation can be edited only after dispatch and before a response is received.")
        record_audit(session, event_id, "invitation", invitation.id, "participation_updated",
                     before={"status": invitation.status}, after={"status": payload.status})
        invitation.status = payload.status
        session.add(invitation)
    return Response(status_code=204)


@router.post("/events/{event_id}/versions/{version_id}/responses/simulate", response_model=list[IntakeResult])
def simulate(event_id: UUID, version_id: UUID, payload: SimulationRequest, request: Request):
    with _session(request, write=True) as session:
        version = issued_version(session, event_id, version_id)
        event = _event(session, event_id)
        mismatch = fixture_mismatch(issued_requirements(session, version), event.seed_key == DEMO_SEED_KEY)
        if mismatch:
            raise HTTPException(409, mismatch)
        invited = list(session.exec(select(Vendor).join(MailboxMessage, MailboxMessage.vendor_id == Vendor.id)
                       .where(MailboxMessage.version_id == version.id, MailboxMessage.direction == "outbound",
                              MailboxMessage.transport == provider.transport, Vendor.fictional.is_(True),
                              Vendor.vendor_code.in_(SYNTHETIC_QUOTES)).order_by(Vendor.vendor_code)))
        if payload.vendor_id:
            invited = [vendor for vendor in invited if vendor.id == payload.vendor_id]
            if not invited:
                raise HTTPException(409, "Send this fictional supplier a simulated invitation for the selected version first.")
        elif len(invited) != len(SYNTHETIC_QUOTES):
            raise HTTPException(409, "Send simulated invitations to all five demo suppliers before using Simulate all five.")
        store = DocumentStore(request.app.state.settings)
        results = []
        for vendor in invited:
            envelope, documents = fixture_response(vendor)
            results.append(receive_response(session, store, version, vendor, provider.transport,
                            f"reply-{version.id}-{vendor.vendor_code}", ReceivedResponse(envelope, documents)))
        return results


@router.post("/events/{event_id}/versions/{version_id}/responses", response_model=IntakeResult)
def upload_response(event_id: UUID, version_id: UUID, request: Request, request_id: Annotated[UUID, Form()],
                    subject: Annotated[str, Form(max_length=300)] = "", body: Annotated[str, Form(max_length=MAX_BODY_LENGTH)] = "",
                    sender: Annotated[str, Form(max_length=320)] = "", vendor_id: Annotated[UUID | None, Form()] = None,
                    predecessor_id: Annotated[UUID | None, Form()] = None, files: list[UploadFile] = File(default=[])):
    response = prepare_manual_response(subject, body, sender, read_uploads(files))
    with _session(request, write=True) as session:
        version = issued_version(session, event_id, version_id)
        vendor = vendor_for(session, vendor_id) if vendor_id else None
        return receive_response(session, DocumentStore(request.app.state.settings), version, vendor, "manual",
                                str(request_id), response, predecessor_id)


@router.patch("/events/{event_id}/messages/{message_id}/associate", response_model=IntakeResult)
def assign_supplier(event_id: UUID, message_id: UUID, payload: AssociationRequest, request: Request):
    with _session(request, write=True) as session:
        message = _message(session, event_id, message_id)
        if message.direction != "inbound":
            raise HTTPException(422, "Only an unmatched incoming response may be associated.")
        version = issued_version(session, event_id, payload.version_id)
        vendor = vendor_for(session, payload.vendor_id)
        associate_response(session, message, version, vendor, documents_for(session, message.id), payload.predecessor_id)
        return IntakeResult(message_id=message.id)


@router.get("/events/{event_id}/messages/{message_id}", response_model=MessageDetail)
def detail(event_id: UUID, message_id: UUID, request: Request):
    with _session(request) as session:
        message = _message(session, event_id, message_id)
        if message.direction == "outbound":
            require_safe_supplier_release(issued_requirements(session, issued_version(session, event_id, message.version_id)))
        overview = message_rows(session, MESSAGE_ROWS.where(MailboxMessage.id == message.id))[0]
        documents = [DocumentRead.model_validate(doc, from_attributes=True) for doc in documents_for(session, message.id)]
        history = []
        prior = None
        if message.submission_id:
            submission = session.get(Submission, message.submission_id)
            prior = submission.supersedes_submission_id
            history = message_rows(session, MESSAGE_ROWS.where(MailboxMessage.version_id == message.version_id,
                MailboxMessage.vendor_id == message.vendor_id, MailboxMessage.submission_id.is_not(None))
                .order_by(Submission.revision_number.desc()))
        audit = list(session.exec(select(AuditEvent.action).where(AuditEvent.event_id == event_id,
                     AuditEvent.entity_type == "mailbox_message", AuditEvent.entity_id == message_id)
                     .order_by(AuditEvent.created_at, AuditEvent.id)))
        return MessageDetail(**overview.model_dump(), body=message.body, source_message_id=message.source_message_id,
                             documents=documents, history=history, supersedes_submission_id=prior, audit_actions=audit,
                             intake_status=("completed" if message.submission_id else "needs_review") if message.direction == "inbound" else None,
                             quotation_validation_status="pending" if message.submission_id else None,
                             supplier_qualification_status="pending" if message.submission_id else None)


@router.get("/events/{event_id}/messages/{message_id}/documents/{document_id}")
def download(event_id: UUID, message_id: UUID, document_id: UUID, request: Request):
    with _session(request) as session:
        message = _message(session, event_id, message_id)
        original = session.get(MailboxDocument, document_id)
        if original is None or original.message_id != message_id:
            raise HTTPException(404, "Original document not found for this response.")
        if message.direction == "outbound":
            require_safe_supplier_release(issued_requirements(session, issued_version(session, event_id, message.version_id)))
        content = DocumentStore(request.app.state.settings).read(original.sha256, original.size_bytes)
        return Response(content, media_type=original.media_type, headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(original.original_filename, safe=""),
            "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
        })


@router.get("/events/{event_id}/messages/{message_id}/documents/{document_id}/pages/{page_number}")
def pdf_page(event_id: UUID, message_id: UUID, document_id: UUID, page_number: int, request: Request):
    from app.pdf_extraction import render_page_png
    if page_number < 1 or page_number > 100:
        raise HTTPException(422, "Select a PDF page between 1 and 100.")
    with _session(request) as session:
        message = _message(session, event_id, message_id)
        original = session.get(MailboxDocument, document_id)
        if original is None or original.message_id != message_id or original.media_type != "application/pdf":
            raise HTTPException(404, "PDF page not found for this response.")
        if message.direction == "outbound":
            require_safe_supplier_release(issued_requirements(session, issued_version(session, event_id, message.version_id)))
        content = DocumentStore(request.app.state.settings).read(original.sha256, original.size_bytes)
    try:
        image = render_page_png(content, page_number)
    except Exception as error:
        raise HTTPException(422, "This PDF page could not be rendered. Download the original document for review.") from error
    return Response(image, media_type="image/png", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.get("/events/{event_id}/responses/{response_id}/handoff", response_model=ExtractionResponse)
def handoff(event_id: UUID, response_id: UUID, request: Request):
    with _session(request) as session:
        return extraction_handoff(session, _event(session, event_id), response_id)
