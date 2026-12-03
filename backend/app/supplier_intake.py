import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.models import Attachment, Invitation, MailboxDocument, MailboxMessage, RFxVersion, SourcingEvent, Submission, Vendor, utc_now
from app.rfx_versions import record_audit
from app.supplier_documents import Document, DocumentStore, MEDIA_TYPES, check_document_limits, read_email
from app.supplier_mail import BUYER_MAILBOX, Envelope


class DocumentRead(BaseModel):
    id: UUID
    original_filename: str
    media_type: str
    size_bytes: int
    sha256: str
    role: str
    duplicate: bool


class MessageRead(BaseModel):
    id: UUID
    event_id: UUID
    version_id: UUID
    version_number: int
    vendor_id: UUID | None
    vendor_name: str | None
    submission_id: UUID | None
    revision_number: int | None
    in_reply_to_id: UUID | None
    subject: str
    sender: str
    recipient: str
    transport: str
    direction: str
    created_at: datetime
    document_count: int
    late: bool
    older_version: bool
    processing_status: str


class MessageDetail(MessageRead):
    body: str
    source_message_id: str | None
    documents: list[DocumentRead]
    history: list[MessageRead]
    supersedes_submission_id: UUID | None
    audit_actions: list[str]
    intake_status: Literal["completed", "needs_review"] | None
    quotation_validation_status: Literal["pending"] | None
    supplier_qualification_status: Literal["pending"] | None


class IntakeResult(BaseModel):
    message_id: UUID
    duplicate: bool = False


class ExtractionDocument(BaseModel):
    id: UUID
    original_filename: str
    storage_key: str
    media_type: str
    size_bytes: int
    sha256: str
    role: str


class ExtractionResponse(BaseModel):
    response_id: UUID
    event_id: UUID
    version_id: UUID
    version_number: int
    supplier_id: UUID
    email_body: str
    documents: list[ExtractionDocument]
    processing_state: str
    revision: int
    supersedes_response_id: UUID | None


@dataclass
class ReceivedResponse:
    envelope: Envelope
    documents: list[Document]
    source_message_id: str | None = None


def prepare_manual_response(subject: str, body: str, sender: str, documents: list[Document]) -> ReceivedResponse:
    emails = [document for document in documents if document.media_type == MEDIA_TYPES[".eml"]]
    if len(emails) > 1:
        raise HTTPException(422, "Submit each original email as a separate response.")
    original = read_email(emails[0]) if emails else None
    if original:
        # The email is the evidence. Form fields may supply metadata absent from its envelope.
        subject = original.subject or subject
        sender = original.sender or sender
        body = original.body if original.body.strip() else body
        documents.extend(original.attachments)
    check_document_limits(documents)
    if not subject.strip():
        raise HTTPException(422, "Enter a response subject or attach an email with its original subject.")
    if not documents and not body.strip():
        raise HTTPException(422, "Add the original email body or attach at least one supplier document.")
    return ReceivedResponse(Envelope(sender, original.recipient if original else BUYER_MAILBOX, subject, body),
                            documents, original.message_id if original else None)


def vendor_for(session: Session, vendor_id: UUID) -> Vendor:
    vendor = session.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(404, "Supplier not found in the vendor master.")
    return vendor


def documents_for(session: Session, message_id: UUID) -> list[MailboxDocument]:
    return list(session.exec(select(MailboxDocument).where(MailboxDocument.message_id == message_id)
                             .order_by(MailboxDocument.original_filename, MailboxDocument.id)))


def persist_documents(session: Session, store: DocumentStore, message: MailboxMessage,
                      source: list[Document]) -> list[MailboxDocument]:
    check_document_limits(source)
    known_hashes = set()
    if message.direction == "inbound" and source:
        known_hashes = set(session.exec(select(MailboxDocument.sha256)
            .join(MailboxMessage, MailboxMessage.id == MailboxDocument.message_id)
            .where(MailboxMessage.event_id == message.event_id, MailboxMessage.direction == "inbound",
                   MailboxDocument.sha256.in_([document.digest for document in source]))))
    originals = []
    for document in source:
        digest = store.store(document)
        original = MailboxDocument(message_id=message.id, original_filename=document.filename,
                                   media_type=document.media_type, size_bytes=len(document.content), sha256=digest,
                                   role=document.role, duplicate=digest in known_hashes)
        session.add(original)
        originals.append(original)
        known_hashes.add(digest)
    return originals


def associate_response(session: Session, message: MailboxMessage, version: RFxVersion,
                       vendor: Vendor, documents: list[MailboxDocument], prior_id: UUID | None) -> Submission:
    if message.submission_id:
        raise HTTPException(409, "This response already has a supplier and issued version. The original association is preserved.")
    latest = session.exec(select(Submission).where(Submission.version_id == version.id, Submission.vendor_id == vendor.id)
                          .order_by(Submission.revision_number.desc())).first()
    if latest and (not prior_id or prior_id != latest.id):
        raise HTTPException(409, f"This supplier already has revision {latest.revision_number} for this RFx version. Select the latest saved response as the predecessor to submit a revision.")
    if prior_id and latest is None:
        raise HTTPException(422, "The referenced previous response does not belong to this supplier and issued RFx version.")
    submission = Submission(version_id=version.id, vendor_id=vendor.id,
                            revision_number=latest.revision_number + 1 if latest else 1,
                            supersedes_submission_id=latest.id if latest else None,
                            received_at=message.created_at, status="awaiting_extraction")
    session.add(submission)
    session.flush()
    before = {"version_id": message.version_id, "vendor_id": message.vendor_id}
    message.version_id, message.vendor_id, message.submission_id = version.id, vendor.id, submission.id
    invitation = session.exec(select(Invitation).where(Invitation.version_id == version.id,
                                                       Invitation.vendor_id == vendor.id)).first()
    if invitation:
        message.invitation_id = invitation.id
        invitation.status = "received"
        session.add(invitation)
        outbound = session.exec(select(MailboxMessage).where(MailboxMessage.invitation_id == invitation.id,
                                                             MailboxMessage.direction == "outbound")).first()
        message.in_reply_to_id = outbound.id if outbound else None
    session.add(message)
    for document in documents:
        session.add(Attachment(id=document.id, submission_id=submission.id,
                               storage_path=f"{document.sha256[:2]}/{document.sha256}",
                               original_filename=document.original_filename, media_type=document.media_type,
                               size_bytes=document.size_bytes, sha256=document.sha256, role=document.role,
                               created_at=message.created_at))
    record_audit(session, message.event_id, "mailbox_message", message.id, "associated", before=before,
                 after={"version_id": version.id, "vendor_id": vendor.id, "submission_id": submission.id, "revision": submission.revision_number})
    return submission


def receive_response(session: Session, store: DocumentStore, version: RFxVersion, vendor: Vendor | None,
                     transport: str, message_key: str, response: ReceivedResponse,
                     prior_id: UUID | None = None) -> IntakeResult:
    check_document_limits(response.documents)
    if vendor is None and prior_id is not None:
        raise HTTPException(422, "Choose the supplier before submitting a revised quotation.")
    envelope = response.envelope
    fingerprint = sha256(json.dumps([
        str(version.id), str(vendor.id) if vendor else None,
        envelope.sender, envelope.recipient, envelope.subject, envelope.body,
        [(doc.filename, doc.digest) for doc in response.documents],
    ], ensure_ascii=True).encode()).hexdigest()
    scope = select(MailboxMessage).where(MailboxMessage.event_id == version.event_id, MailboxMessage.direction == "inbound")
    existing = session.exec(scope.where(MailboxMessage.transport == transport, MailboxMessage.message_key == message_key)).first()
    if existing is None and response.source_message_id:
        existing = session.exec(scope.where(MailboxMessage.source_message_id == response.source_message_id)).first()
    if existing is None:
        existing = session.exec(scope.where(MailboxMessage.payload_sha256 == fingerprint)).first()
    if existing:
        if existing.payload_sha256 != fingerprint:
            raise HTTPException(409, "This message identifier already belongs to different content. Review the saved response before submitting a new one.")
        record_audit(session, existing.event_id, "mailbox_message", existing.id, "duplicate_receive_prevented")
        return IntakeResult(message_id=existing.id, duplicate=True)
    message = MailboxMessage(
        event_id=version.event_id, version_id=version.id, direction="inbound", transport=transport,
        message_key=message_key, source_message_id=response.source_message_id,
        sender=envelope.sender, recipient=envelope.recipient, subject=envelope.subject, body=envelope.body,
        payload_sha256=fingerprint, created_at=utc_now(),
    )
    session.add(message)
    session.flush()
    documents = persist_documents(session, store, message, response.documents)
    record_audit(session, message.event_id, "mailbox_message", message.id, "received",
                 after={"version_id": version.id, "documents": len(documents), "duplicate_documents": sum(doc.duplicate for doc in documents)})
    if vendor:
        associate_response(session, message, version, vendor, documents, prior_id)
    return IntakeResult(message_id=message.id)


def message_rows(session: Session, statement) -> list[MessageRead]:
    rows = list(session.exec(statement.join(RFxVersion, RFxVersion.id == MailboxMessage.version_id)
        .outerjoin(Vendor, Vendor.id == MailboxMessage.vendor_id)
        .outerjoin(Submission, Submission.id == MailboxMessage.submission_id)))
    if not rows:
        return []
    counts = Counter(session.exec(select(MailboxDocument.message_id).where(MailboxDocument.message_id.in_([row[0].id for row in rows]))))
    return [MessageRead(
        id=message.id, event_id=message.event_id, version_id=version.id, version_number=version.version_number,
        vendor_id=message.vendor_id, vendor_name=vendor.display_name if vendor else None,
        submission_id=message.submission_id, revision_number=submission.revision_number if submission else None,
        in_reply_to_id=message.in_reply_to_id, subject=message.subject, sender=message.sender, recipient=message.recipient,
        transport=message.transport, direction=message.direction, created_at=message.created_at,
        document_count=counts[message.id],
        late=bool(message.direction == "inbound" and version.response_deadline and message.created_at > version.response_deadline),
        older_version=version.status == "superseded",
        processing_status="simulated_dispatch" if message.direction == "outbound" else submission.status if submission else "needs_association",
    ) for message, version, vendor, submission in rows]


def extraction_handoff(session: Session, event: SourcingEvent, response_id: UUID) -> ExtractionResponse:
    submission = session.get(Submission, response_id)
    message = session.exec(select(MailboxMessage).where(MailboxMessage.event_id == event.id,
                                                        MailboxMessage.submission_id == response_id)).first()
    if submission is None or message is None:
        raise HTTPException(404, "Associated supplier response not found for this event.")
    version = session.get(RFxVersion, submission.version_id)
    attachments = session.exec(select(Attachment).where(Attachment.submission_id == submission.id)
                               .order_by(Attachment.original_filename, Attachment.id))
    return ExtractionResponse(response_id=submission.id, event_id=event.id, version_id=version.id,
                              version_number=version.version_number, supplier_id=submission.vendor_id,
                              email_body=message.body, processing_state=submission.status, revision=submission.revision_number,
                              supersedes_response_id=submission.supersedes_submission_id,
                              documents=[ExtractionDocument(id=attachment.id, original_filename=attachment.original_filename,
                                  storage_key=attachment.storage_path, media_type=attachment.media_type,
                                  size_bytes=attachment.size_bytes, sha256=attachment.sha256, role=attachment.role) for attachment in attachments])
