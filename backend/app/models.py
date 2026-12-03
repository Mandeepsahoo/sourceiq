from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4

from pydantic import AwareDatetime
from sqlalchemy import CheckConstraint, Column, Index, LargeBinary, Numeric, Text, UniqueConstraint, text
from sqlmodel import Field, SQLModel

from app.sql_types import UTCDateTime

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SourcingEvent(SQLModel, table=True):
    __tablename__ = "sourcingevent"
    __table_args__ = (
        UniqueConstraint("seed_key", name="uq_sourcing_event_seed_key"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    seed_key: Optional[str] = Field(default=None, max_length=100)
    title: str = Field(index=True, min_length=1, max_length=160)
    objective: str = Field(default="", max_length=2000)
    category: str = Field(default="corrugated_packaging", max_length=100)
    status: str = Field(default="draft", max_length=24)
    base_currency: str = Field(default="INR", max_length=3)
    delivery_location: str = Field(default="", max_length=300)
    delivery_date: Optional[date] = None
    response_deadline: AwareDatetime | None = Field(
        default=None, sa_column=Column(UTCDateTime(), nullable=True)
    )
    commercial_basis: str = Field(default="pre_tax_material_cost", max_length=100)
    historical_annual_spend: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(20, 2), nullable=True)
    )
    historical_spend_period: Optional[str] = Field(default=None, max_length=16)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False, index=True)
    )
    updated_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class RFxVersion(SQLModel, table=True):
    __tablename__ = "rfx_version"
    __table_args__ = (
        UniqueConstraint("event_id", "version_number", name="uq_rfx_version_number"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    event_id: UUID = Field(foreign_key="sourcingevent.id", index=True)
    version_number: int = Field(default=1, ge=1)
    status: str = Field(default="draft", max_length=24)
    base_currency: str = Field(default="INR", max_length=3)
    delivery_location: str = Field(default="", max_length=300)
    delivery_date: Optional[date] = None
    response_deadline: AwareDatetime | None = Field(
        default=None, sa_column=Column(UTCDateTime(), nullable=True)
    )
    commercial_basis: str = Field(default="pre_tax_material_cost", max_length=100)
    commercial_terms: str = Field(default="", max_length=5000)
    buyer_private_notes: str = Field(default="", sa_column=Column(Text, nullable=False))
    procurement_basis_json: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    unresolved_requirements_json: str = Field(default="[]", sa_column=Column(Text, nullable=False))
    field_provenance_json: str = Field(default="{}", max_length=20000)
    published_at: AwareDatetime | None = Field(
        default=None, sa_column=Column(UTCDateTime(), nullable=True)
    )
    supersedes_version_id: Optional[UUID] = Field(
        default=None, foreign_key="rfx_version.id"
    )
    snapshot_title: str | None = Field(default=None, max_length=160)
    snapshot_objective: str | None = Field(default=None, max_length=2000)
    snapshot_category: str | None = Field(default=None, max_length=100)
    revision_reason: str | None = Field(default=None, max_length=1000)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class RFxConversation(SQLModel, table=True):
    __tablename__ = "rfx_conversation"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    event_id: UUID = Field(foreign_key="sourcingevent.id", index=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )
    updated_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class RFxConversationMessage(SQLModel, table=True):
    __tablename__ = "rfx_conversation_message"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    conversation_id: UUID = Field(foreign_key="rfx_conversation.id", index=True)
    role: str = Field(max_length=16)
    content: str = Field(max_length=12000)
    turn_feedback_json: Optional[str] = None
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class RFxComposerAttachment(SQLModel, table=True):
    __tablename__ = "rfx_composer_attachment"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    conversation_id: UUID = Field(foreign_key="rfx_conversation.id", index=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    message_id: UUID | None = Field(default=None, foreign_key="rfx_conversation_message.id", index=True)
    filename: str = Field(max_length=255)
    content: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    size_bytes: int
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class RFxBuyerTurn(SQLModel, table=True):
    __tablename__ = "rfx_buyer_turn"

    message_id: UUID = Field(primary_key=True, foreign_key="rfx_conversation_message.id")
    attachment_id: UUID | None = Field(default=None, foreign_key="rfx_composer_attachment.id")
    processing_owner: str | None = Field(default=None, max_length=96)
    state: str = Field(default="processing", max_length=16)
    updated_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class RFxLine(SQLModel, table=True):
    __tablename__ = "rfx_line"
    __table_args__ = (
        UniqueConstraint("version_id", "line_code", name="uq_rfx_line_code"),
        CheckConstraint(
            "requested_quantity IS NULL OR requested_quantity > 0",
            name="ck_rfx_line_positive_quantity",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    line_code: str = Field(index=True, max_length=32)
    description: str = Field(max_length=500)
    specifications_json: str = Field(default="{}", sa_column=Column(Text, nullable=False))
    requested_quantity: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 4), nullable=True)
    )
    requested_uom: str = Field(default="finished_carton", max_length=40)
    conversion_weight_kg: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 6), nullable=True)
    )
    delivery_requirement: str = Field(default="", max_length=500)


class RFxRequirementImport(SQLModel, table=True):
    __tablename__ = "rfx_requirement_import"
    __table_args__ = (UniqueConstraint("version_id", "sha256", name="uq_rfx_requirement_file"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    sha256: str = Field(max_length=64)
    filename: str = Field(max_length=255)
    original_file: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    report_json: str = Field(sa_column=Column(Text, nullable=False))
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class HistoricalSpendRecord(SQLModel, table=True):
    __tablename__ = "historical_spend_record"
    __table_args__ = (
        UniqueConstraint("line_id", "period", name="uq_historical_line_period"),
        CheckConstraint("quantity > 0", name="ck_history_positive_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_history_nonnegative_unit_price"),
        CheckConstraint("extended_spend >= 0", name="ck_history_nonnegative_spend"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    line_id: UUID = Field(foreign_key="rfx_line.id", index=True)
    period: str = Field(max_length=16)
    quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    uom: str = Field(default="finished_carton", max_length=40)
    unit_price: Decimal = Field(sa_column=Column(Numeric(18, 10), nullable=False))
    extended_spend: Decimal = Field(
        sa_column=Column(Numeric(20, 2), nullable=False)
    )
    currency: str = Field(default="INR", max_length=3)
    source_note: str = Field(default="Synthetic historical ledger", max_length=500)


class Vendor(SQLModel, table=True):
    __tablename__ = "vendor"
    __table_args__ = (UniqueConstraint("vendor_code", name="uq_vendor_code"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    vendor_code: str = Field(index=True, max_length=24)
    legal_name: str = Field(max_length=200)
    display_name: str = Field(max_length=160)
    fictional: bool = Field(default=True)
    city: str = Field(default="", max_length=100)
    region: str = Field(default="", max_length=100)
    annual_capacity_cartons: int = Field(gt=0)
    profile_notes: str = Field(default="", max_length=2000)
    active: bool = Field(default=True)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class QuestionnaireQuestion(SQLModel, table=True):
    __tablename__ = "questionnaire_question"
    __table_args__ = (
        UniqueConstraint("version_id", "question_code", name="uq_question_code"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    question_code: str = Field(index=True, max_length=24)
    prompt: str = Field(max_length=1200)
    answer_type: str = Field(default="text", max_length=32)
    mandatory: bool = Field(default=False)
    evidence_required: bool = Field(default=False)
    evaluation_rule: str = Field(default="", max_length=1000)
    display_order: int = Field(default=0, ge=0)


class Invitation(SQLModel, table=True):
    __tablename__ = "invitation"
    __table_args__ = (
        UniqueConstraint("version_id", "vendor_id", name="uq_invitation_vendor"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    vendor_id: UUID = Field(foreign_key="vendor.id", index=True)
    channel: str = Field(default="simulated_email", max_length=40)
    status: str = Field(default="draft", max_length=24)
    dispatch_attempts: int = Field(default=0, ge=0)
    dispatch_error: str | None = Field(default=None, max_length=500)
    is_simulated: bool = Field(default=True)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class Submission(SQLModel, table=True):
    __tablename__ = "submission"
    __table_args__ = (
        UniqueConstraint(
            "version_id", "vendor_id", "revision_number", name="uq_submission_revision"
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    vendor_id: UUID = Field(foreign_key="vendor.id", index=True)
    revision_number: int = Field(default=1, ge=1)
    status: str = Field(default="received", max_length=24)
    received_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )
    supersedes_submission_id: Optional[UUID] = Field(
        default=None, foreign_key="submission.id"
    )
    authoritative: bool = Field(default=False)


class Attachment(SQLModel, table=True):
    __tablename__ = "attachment"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    submission_id: UUID = Field(foreign_key="submission.id", index=True)
    storage_path: str = Field(max_length=1000)
    original_filename: str = Field(max_length=255)
    media_type: str = Field(max_length=120)
    size_bytes: int = Field(ge=0)
    sha256: str = Field(default="", max_length=64)
    role: str = Field(default="supplier_response", max_length=40)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class MailboxMessage(SQLModel, table=True):
    __tablename__ = "mailbox_message"
    __table_args__ = (
        UniqueConstraint("event_id", "transport", "message_key", name="uq_mailbox_identity"),
        UniqueConstraint("event_id", "source_message_id", name="uq_mailbox_source_identity"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    event_id: UUID = Field(foreign_key="sourcingevent.id", index=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    vendor_id: UUID | None = Field(default=None, foreign_key="vendor.id", index=True)
    invitation_id: UUID | None = Field(default=None, foreign_key="invitation.id", index=True)
    submission_id: UUID | None = Field(default=None, foreign_key="submission.id", unique=True)
    in_reply_to_id: UUID | None = Field(default=None, foreign_key="mailbox_message.id")
    direction: str = Field(max_length=12)
    transport: str = Field(max_length=24)
    message_key: str = Field(max_length=100)
    source_message_id: str | None = Field(default=None, max_length=255)
    sender: str = Field(default="", max_length=320)
    recipient: str = Field(default="", max_length=320)
    subject: str = Field(max_length=300)
    body: str = Field(default="", sa_column=Column(Text, nullable=False))
    payload_sha256: str = Field(default="", max_length=64)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class MailboxDocument(SQLModel, table=True):
    __tablename__ = "mailbox_document"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    message_id: UUID = Field(foreign_key="mailbox_message.id", index=True)
    original_filename: str = Field(max_length=255)
    media_type: str = Field(max_length=120)
    size_bytes: int = Field(ge=1)
    sha256: str = Field(index=True, max_length=64)
    role: str = Field(default="supplier_response", max_length=40)
    duplicate: bool = Field(default=False)


class ExtractionRun(SQLModel, table=True):
    __tablename__ = "extraction_run"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    submission_id: UUID = Field(foreign_key="submission.id", index=True)
    status: str = Field(default="processing", max_length=24)
    parser_version: str = Field(default="", max_length=100)
    model_identifier: str = Field(default="", max_length=160)
    prompt_schema_version: str = Field(default="", max_length=100)
    failure_category: Optional[str] = Field(default=None, max_length=100)
    safe_diagnostic: Optional[str] = Field(default=None, max_length=2000)
    started_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )
    completed_at: AwareDatetime | None = Field(
        default=None, sa_column=Column(UTCDateTime(), nullable=True)
    )


class ExtractionSourceRun(SQLModel, table=True):
    __tablename__ = "extraction_source_run"
    __table_args__ = (
        Index("uq_extraction_source_active", "submission_id", "source_id", "config_sha256",
              unique=True, sqlite_where=text("owner IS NOT NULL")),
    )

    run_id: UUID = Field(foreign_key="extraction_run.id", primary_key=True)
    submission_id: UUID = Field(foreign_key="submission.id", index=True)
    source_id: UUID = Field(index=True)
    source_sha256: str = Field(max_length=64)
    physical_format: str = Field(max_length=32)
    config_sha256: str = Field(max_length=64)
    schema_version: str = Field(max_length=64)
    prompt_version: str = Field(max_length=64)
    owner: str | None = Field(default=None, max_length=150)
    predecessor_run_id: UUID | None = Field(default=None, foreign_key="extraction_run.id")
    queued_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))
    progressed_at: AwareDatetime | None = Field(default=None, sa_column=Column(UTCDateTime(), nullable=True))
    completed_batches: int | None = None
    total_batches: int | None = None
    parsed_json: str | None = Field(default=None, sa_column=Column(Text))
    raw_attempts_json: str | None = Field(default=None, sa_column=Column(Text))
    extraction_json: str | None = Field(default=None, sa_column=Column(Text))
    evidence_json: str = Field(default="[]", sa_column=Column(Text, nullable=False))
    issues_json: str = Field(default="[]", sa_column=Column(Text, nullable=False))


class ExtractedQuoteLine(SQLModel, table=True):
    __tablename__ = "extracted_quote_line"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    extraction_run_id: UUID = Field(foreign_key="extraction_run.id", index=True)
    source_line_identifier: Optional[str] = Field(default=None, max_length=160)
    source_description: str = Field(default="", max_length=1000)
    quoted_quantity: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 4), nullable=True)
    )
    raw_unit_price: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 6), nullable=True)
    )
    source_currency: Optional[str] = Field(default=None, max_length=3)
    source_uom: Optional[str] = Field(default=None, max_length=40)
    quoted_pack_size: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 4), nullable=True)
    )
    match_candidate_line_id: Optional[UUID] = Field(
        default=None, foreign_key="rfx_line.id"
    )
    match_state: str = Field(default="needs_review", max_length=32)
    source_reference_json: str = Field(default="{}", max_length=2000)
    review_state: str = Field(default="extracted", max_length=24)
    validation_issues_json: str = Field(default="[]", max_length=4000)
    raw_source_text: str = Field(default="", max_length=4000)


class QuoteLineMapping(SQLModel, table=True):
    __tablename__ = "quote_line_mapping"
    __table_args__ = (UniqueConstraint("source_run_id", "line_index", name="uq_source_quote_mapping_line"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    source_run_id: UUID = Field(foreign_key="extraction_source_run.run_id", index=True)
    line_index: int = Field(ge=0)
    line_fingerprint: str = Field(max_length=64)
    status: str = Field(default="needs_review", max_length=32)
    suggested_rfx_line_id: UUID | None = Field(default=None, foreign_key="rfx_line.id", index=True)
    confirmed_rfx_line_id: UUID | None = Field(default=None, foreign_key="rfx_line.id", index=True)
    suggestion_json: str = Field(default="{}", sa_column=Column(Text, nullable=False))
    decision_reason: str | None = Field(default=None, max_length=1000)
    updated_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class QuoteLineMappingDecision(SQLModel, table=True):
    __tablename__ = "quote_line_mapping_decision"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    mapping_id: UUID = Field(foreign_key="quote_line_mapping.id", index=True)
    action: str = Field(max_length=24)
    previous_rfx_line_id: UUID | None = Field(default=None, foreign_key="rfx_line.id")
    selected_rfx_line_id: UUID | None = Field(default=None, foreign_key="rfx_line.id")
    reason: str = Field(max_length=1000)
    actor: str = Field(default="Category Buyer", max_length=160)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class QuoteTerm(SQLModel, table=True):
    __tablename__ = "quote_term"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    extraction_run_id: UUID = Field(foreign_key="extraction_run.id", index=True)
    term_type: str = Field(max_length=60)
    raw_text: str = Field(max_length=2000)
    interpreted_value_json: str = Field(default="{}", max_length=2000)
    scope: str = Field(default="unknown", max_length=40)
    applicability: str = Field(default="unknown", max_length=500)
    source_reference_json: str = Field(default="{}", max_length=1000)
    review_state: str = Field(default="needs_review", max_length=24)


class NormalizedQuoteLine(SQLModel, table=True):
    __tablename__ = "normalized_quote_line"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    extracted_quote_line_id: UUID = Field(
        foreign_key="extracted_quote_line.id", index=True
    )
    rfx_line_id: UUID = Field(foreign_key="rfx_line.id", index=True)
    conversion_factor: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 8), nullable=True)
    )
    conversion_source: Optional[str] = Field(default=None, max_length=500)
    fx_rate: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 8), nullable=True)
    )
    fx_direction: Optional[str] = Field(default=None, max_length=12)
    fx_as_of: Optional[date] = None
    normalized_unit_rate: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 6), nullable=True)
    )
    extended_amount: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(20, 2), nullable=True)
    )
    comparable_amount: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(20, 2), nullable=True)
    )
    calculation_version: str = Field(default="", max_length=100)
    comparison_basis: str = Field(default="pre_tax_material_cost", max_length=100)
    calculation_state: str = Field(default="blocked", max_length=24)
    blockers_json: str = Field(default="[]", max_length=4000)


class QuoteNormalizationSnapshot(SQLModel, table=True):
    """Append-only calculated result tied to one immutable source line and mapping decision."""
    __tablename__ = "quote_normalization_snapshot"
    __table_args__ = (UniqueConstraint("source_run_id", "line_index", "input_fingerprint",
                                       name="uq_quote_normalization_input"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    source_run_id: UUID = Field(foreign_key="extraction_source_run.run_id", index=True)
    line_index: int = Field(ge=0)
    mapping_id: UUID = Field(foreign_key="quote_line_mapping.id", index=True)
    input_fingerprint: str = Field(max_length=64)
    source_values_json: str = Field(sa_column=Column(Text, nullable=False))
    result_json: str = Field(sa_column=Column(Text, nullable=False))
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class QuoteFieldCorrection(SQLModel, table=True):
    """Append-only buyer correction; never overwrites source extraction content."""
    __tablename__ = "quote_field_correction"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    source_run_id: UUID = Field(foreign_key="extraction_source_run.run_id", index=True)
    line_index: int = Field(ge=0)
    field_name: str = Field(max_length=64)
    original_value: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    prior_corrected_value: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    corrected_value: str = Field(sa_column=Column(Text, nullable=False))
    reason: str = Field(max_length=1000)
    actor: str = Field(default="Category Buyer", max_length=160)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class QuoteTermReviewDecision(SQLModel, table=True):
    """Append-only buyer disposition of a source-backed supplier commercial term."""
    __tablename__ = "quote_term_review_decision"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    source_run_id: UUID = Field(foreign_key="extraction_source_run.run_id", index=True)
    field_path: str = Field(max_length=240, index=True)
    action: str = Field(max_length=24)
    scope: str = Field(max_length=32)
    applicability: str = Field(default="", max_length=1000)
    reason: str = Field(max_length=1000)
    actor: str = Field(default="Category Buyer", max_length=160)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class QuoteTermNormalizationApplication(SQLModel, table=True):
    """Explicit deterministic calculation effect attached to a buyer term decision."""
    __tablename__ = "quote_term_normalization_application"
    __table_args__ = (
        UniqueConstraint("decision_id", name="uq_quote_term_application_decision"),
        CheckConstraint("rate_percent >= 0 AND rate_percent <= 100", name="ck_quote_term_application_rate"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    decision_id: UUID = Field(foreign_key="quote_term_review_decision.id", index=True)
    operation: str = Field(max_length=40)
    rate_percent: Decimal = Field(sa_column=Column(Numeric(9, 6), nullable=False))
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class QuoteLineMoqApplication(SQLModel, table=True):
    """Buyer-confirmed, source-backed MOQ used only as a deterministic eligibility constraint."""
    __tablename__ = "quote_line_moq_application"
    __table_args__ = (UniqueConstraint("decision_id", name="uq_quote_line_moq_decision"),
                      CheckConstraint("quantity > 0", name="ck_quote_line_moq_positive"))

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    decision_id: UUID = Field(foreign_key="quote_term_review_decision.id", index=True)
    quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    uom: str = Field(max_length=40)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class QuoteLineFreightApplication(SQLModel, table=True):
    """Exact, buyer-reviewed line freight rate; never changes the raw quote."""
    __tablename__ = "quote_line_freight_application"
    __table_args__ = (UniqueConstraint("decision_id", name="uq_quote_line_freight_decision"),
                      CheckConstraint("amount >= 0", name="ck_quote_line_freight_nonnegative"))

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    decision_id: UUID = Field(foreign_key="quote_term_review_decision.id", index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(18, 6), nullable=False))
    currency: str = Field(max_length=3)
    uom: str = Field(max_length=40)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class SupplierAnswerDecision(SQLModel, table=True):
    """Append-only review outcome for one extracted questionnaire answer."""
    __tablename__ = "supplier_answer_decision"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    source_run_id: UUID = Field(foreign_key="extraction_source_run.run_id", index=True)
    answer_index: int = Field(ge=0)
    question_id: UUID = Field(foreign_key="questionnaire_question.id", index=True)
    answer_text: str = Field(sa_column=Column(Text, nullable=False))
    outcome: str = Field(max_length=16)
    evidence_json: str = Field(default="[]", sa_column=Column(Text, nullable=False))
    reason: str = Field(max_length=1000)
    actor: str = Field(default="Category Buyer", max_length=160)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class SupplierQualificationSnapshot(SQLModel, table=True):
    __tablename__ = "supplier_qualification_snapshot"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    source_run_id: UUID = Field(foreign_key="extraction_source_run.run_id", index=True)
    submission_id: UUID = Field(foreign_key="submission.id", index=True)
    status: str = Field(default="pending", max_length=24)
    rule_version: str = Field(max_length=100)
    result_json: str = Field(sa_column=Column(Text, nullable=False))
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class SupplierDeliveryCoverageDecision(SQLModel, table=True):
    """Buyer-reviewed site capability tied to one supplier submission and source run."""
    __tablename__ = "supplier_delivery_coverage_decision"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    submission_id: UUID = Field(foreign_key="submission.id", index=True)
    source_run_id: UUID = Field(foreign_key="extraction_source_run.run_id", index=True)
    location: str = Field(max_length=140, index=True)
    outcome: str = Field(max_length=24)
    raw_source_value: str = Field(sa_column=Column(Text, nullable=False))
    evidence_json: str = Field(default="{}", sa_column=Column(Text, nullable=False))
    reason: str = Field(max_length=1000)
    actor: str = Field(default="Category Buyer", max_length=160)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class ComparisonSnapshot(SQLModel, table=True):
    __tablename__ = "comparison_snapshot"
    __table_args__ = (UniqueConstraint("event_id", "version_id", "fingerprint", name="uq_comparison_snapshot_fingerprint"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    event_id: UUID = Field(foreign_key="sourcingevent.id", index=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    fingerprint: str = Field(max_length=64)
    calculation_version: str = Field(max_length=100)
    data_json: str = Field(sa_column=Column(Text, nullable=False))
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class QuestionnaireResponse(SQLModel, table=True):
    __tablename__ = "questionnaire_response"
    __table_args__ = (
        UniqueConstraint(
            "submission_id", "question_id", name="uq_submission_question_response"
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    submission_id: UUID = Field(foreign_key="submission.id", index=True)
    question_id: UUID = Field(foreign_key="questionnaire_question.id", index=True)
    raw_answer: str = Field(default="", max_length=4000)
    interpreted_answer_json: str = Field(default="{}", max_length=4000)
    evidence_references_json: str = Field(default="[]", max_length=2000)
    review_state: str = Field(default="extracted", max_length=24)


class QualificationDecision(SQLModel, table=True):
    __tablename__ = "qualification_decision"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    submission_id: UUID = Field(foreign_key="submission.id", index=True)
    status: str = Field(default="pending", max_length=24)
    rationale: str = Field(default="", max_length=2000)
    reviewer: Optional[str] = Field(default=None, max_length=160)
    rule_version: str = Field(default="", max_length=100)
    decided_at: AwareDatetime | None = Field(
        default=None, sa_column=Column(UTCDateTime(), nullable=True)
    )


class ReviewIssue(SQLModel, table=True):
    __tablename__ = "review_issue"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    submission_id: UUID = Field(foreign_key="submission.id", index=True)
    entity_type: str = Field(max_length=60)
    entity_id: UUID = Field(index=True)
    field_name: Optional[str] = Field(default=None, max_length=120)
    severity: str = Field(default="warning", max_length=24)
    state: str = Field(default="open", max_length=24)
    code: str = Field(max_length=100)
    message: str = Field(max_length=2000)
    resolution: Optional[str] = Field(default=None, max_length=2000)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )
    resolved_at: AwareDatetime | None = Field(
        default=None, sa_column=Column(UTCDateTime(), nullable=True)
    )


class AuditEvent(SQLModel, table=True):
    __tablename__ = "audit_event"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    event_id: UUID = Field(foreign_key="sourcingevent.id", index=True)
    entity_type: str = Field(max_length=60)
    entity_id: UUID = Field(index=True)
    action: str = Field(max_length=100)
    actor: str = Field(default="system", max_length=160)
    before_json: Optional[str] = Field(default=None, max_length=4000)
    after_json: Optional[str] = Field(default=None, max_length=4000)
    reason: Optional[str] = Field(default=None, max_length=1000)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class AnalysisRun(SQLModel, table=True):
    __tablename__ = "analysis_run"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    event_id: UUID = Field(foreign_key="sourcingevent.id", index=True)
    question: str = Field(max_length=2000)
    intent: str = Field(default="", max_length=160)
    data_snapshot_json: str = Field(default="{}", max_length=4000)
    assumptions_json: str = Field(default="{}", max_length=4000)
    # Tool lineage can include a full multi-supplier comparison result. Store it
    # as text so a successful answer is never persisted with its evidence silently removed.
    tool_results_json: str = Field(default="{}", sa_column=Column(Text, nullable=False))
    status: str = Field(default="completed", max_length=24)
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class AnalystConversation(SQLModel, table=True):
    __tablename__ = "analyst_conversation"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    event_id: UUID = Field(foreign_key="sourcingevent.id", index=True)
    version_id: UUID = Field(foreign_key="rfx_version.id", index=True)
    comparison_snapshot_id: UUID = Field(foreign_key="comparison_snapshot.id", index=True)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))
    updated_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class AnalystMessage(SQLModel, table=True):
    __tablename__ = "analyst_message"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    conversation_id: UUID = Field(foreign_key="analyst_conversation.id", index=True)
    role: str = Field(max_length=16)
    content: str = Field(sa_column=Column(Text, nullable=False))
    status: str = Field(default="completed", max_length=24)
    analysis_run_id: UUID | None = Field(default=None, foreign_key="analysis_run.id", index=True)
    created_at: AwareDatetime = Field(default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False))


class AwardScenario(SQLModel, table=True):
    __tablename__ = "award_scenario"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    event_id: UUID = Field(foreign_key="sourcingevent.id", index=True)
    analysis_run_id: Optional[UUID] = Field(
        default=None, foreign_key="analysis_run.id"
    )
    objective: str = Field(max_length=200)
    constraints_json: str = Field(default="{}", max_length=4000)
    eligibility_policy: str = Field(max_length=200)
    calculation_version: str = Field(default="", max_length=100)
    completeness: str = Field(default="partial", max_length=24)
    total_cost: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(20, 2), nullable=True)
    )
    approval_status: str = Field(default="proposed", max_length=24)
    approved_by: Optional[str] = Field(default=None, max_length=160)
    approved_at: AwareDatetime | None = Field(
        default=None, sa_column=Column(UTCDateTime(), nullable=True)
    )
    created_at: AwareDatetime = Field(
        default_factory=utc_now, sa_column=Column(UTCDateTime(), nullable=False)
    )


class Allocation(SQLModel, table=True):
    __tablename__ = "allocation"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    scenario_id: UUID = Field(foreign_key="award_scenario.id", index=True)
    rfx_line_id: UUID = Field(foreign_key="rfx_line.id", index=True)
    vendor_id: Optional[UUID] = Field(default=None, foreign_key="vendor.id")
    extracted_quote_line_id: Optional[UUID] = Field(
        default=None, foreign_key="extracted_quote_line.id"
    )
    quantity: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(18, 4), nullable=True)
    )
    calculated_cost: Optional[Decimal] = Field(
        default=None, sa_column=Column(Numeric(20, 2), nullable=True)
    )
    status: str = Field(default="unawarded", max_length=24)
    evidence_reference_json: str = Field(default="{}", max_length=2000)


class AllocationSiteQuantity(SQLModel, table=True):
    """Reconciled RFx location share for a proposed SKU allocation."""
    __tablename__ = "allocation_site_quantity"
    __table_args__ = (
        UniqueConstraint("allocation_id", "location", name="uq_allocation_site_location"),
        CheckConstraint("percentage > 0 AND percentage <= 100", name="ck_allocation_site_percentage"),
        CheckConstraint("quantity >= 0", name="ck_allocation_site_quantity"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    allocation_id: UUID = Field(foreign_key="allocation.id", index=True)
    location: str = Field(max_length=140)
    percentage: Decimal = Field(sa_column=Column(Numeric(7, 4), nullable=False))
    quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    supplier_coverage_status: str = Field(default="not_assessed", max_length=24)


class SourcingEventCreate(SQLModel):
    title: str = Field(min_length=1, max_length=160)


class SourcingEventRead(SQLModel):
    id: UUID
    title: str
    status: str
    created_at: AwareDatetime
    has_rfx: bool = False
    has_published_rfx: bool = False


class HealthRead(SQLModel):
    status: str
    database: str
