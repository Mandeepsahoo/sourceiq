from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


SCHEMA_VERSION = "7g.1"
PhysicalFormat = Literal["xlsx", "csv", "pdf", "docx", "jpeg", "png", "email_body", "text", "other"]
BusinessPurpose = Literal[
    "commercial_quotation", "technical_proposal", "questionnaire_response", "quality_certificate",
    "technical_datasheet", "commercial_terms", "historical_quotation", "revised_quotation",
    "supporting_document", "unknown",
]
IssueCode = Literal[
    "missing_information", "ambiguity", "conflicting_values", "unreadable_content", "unsupported_format",
    "invalid_source_reference", "partial_extraction", "processing_limitation",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Citation(StrictModel):
    segment: str
    excerpt: str


class Fact(StrictModel):
    status: Literal["stated", "not_stated", "not_applicable", "unreadable", "conflicting"]
    raw_value: str | None
    citations: list[Citation]

    @model_validator(mode="after")
    def validate_value(self):
        if self.status == "stated":
            if self.raw_value is None or not self.raw_value.strip():
                raise ValueError("A stated value requires source wording.")
        elif self.raw_value is not None:
            raise ValueError("Unresolved or inapplicable values must be null.")
        return self


class QuotationHeader(StrictModel):
    quotation_reference: Fact | None
    quotation_date: Fact | None
    validity: Fact | None
    supplier_name: Fact | None
    rfx_reference: Fact | None
    original_currency: Fact | None


class QuotationLine(StrictModel):
    raw_description: Fact | None
    supplier_item_code: Fact | None
    referenced_buyer_sku: Fact | None
    technical_specifications: Fact | None
    dimensions: Fact | None
    dimension_unit: Fact | None
    ply: Fact | None
    gsm: Fact | None
    bursting_strength: Fact | None
    quoted_price: Fact | None
    original_currency: Fact | None
    original_pricing_unit: Fact | None
    pricing_basis_quantity: Fact | None
    pricing_basis_unit: Fact | None
    offered_quantity: Fact | None
    minimum_order_quantity: Fact | None
    lead_time: Fact | None
    item_discount: Fact | None
    conditions: Fact | None
    issues: list[str]
    freight: Fact | None = None
    taxes: Fact | None = None
    validity: Fact | None = None
    buyer_requested_quantity: Fact | None = None


class CommercialTerms(StrictModel):
    payment: Fact | None
    freight_status: Fact | None
    freight_amount: Fact | None
    taxes_and_duties: Fact | None
    delivery: Fact | None
    delivery_locations: Fact | None
    validity: Fact | None
    warranty_or_replacement: Fact | None
    conditions: Fact | None


class Discount(StrictModel):
    discount_type: Fact | None
    value: Fact | None
    scope: Literal["line", "product_group", "quotation"] | None
    applicability: Fact | None
    threshold_quantity: Fact | None
    threshold_amount: Fact | None
    original_wording: Fact | None


class QuestionnaireAnswer(StrictModel):
    question_reference: Fact | None
    original_answer: Fact | None
    structured_answer: Literal["yes", "no"] | None
    answer_status: Literal["stated", "not_stated", "not_applicable", "unreadable", "conflicting", "conditional"]
    documentary_evidence: Fact | None
    candidate_buyer_question_code: str | None = None
    mapping_status: Literal["exact_id", "semantic_candidate", "ambiguous", "unmapped"] = "unmapped"
    answer_scope: Fact | None = None
    measurement_unit: Fact | None = None
    reporting_period: Fact | None = None
    supporting_document_references: list[Fact] = Field(default_factory=list)


class SupportingDocumentFact(StrictModel):
    document_type: Fact | None
    information: Fact | None
    certificate_reference: Fact | None
    issued_on: Fact | None
    expires_on: Fact | None
    issuer: Fact | None
    claims: Fact | None


class GroupPricingObservation(StrictModel):
    product_group: Fact | None
    original_wording: Fact | None
    quoted_price: Fact | None
    original_currency: Fact | None
    pricing_unit: Fact | None
    conditions: Fact | None


class HistoricalReference(StrictModel):
    reference_wording: Fact | None
    reference_type: Literal["previous_quotation", "last_year", "existing_contract", "prior_discussion", "other"]
    referenced_period: Fact | None
    reference_scope: Fact | None
    resolution_status: Literal["unresolved", "ambiguous", "no_candidate"]


class AmendmentObservation(StrictModel):
    original_wording: Fact | None
    amended_field: Fact | None
    previous_value: Fact | None
    replacement_value: Fact | None
    applicable_scope: Fact | None
    precedence: Literal["explicit_supersession", "unclear", "no_supersession"]


class ExtractionIssue(StrictModel):
    code: IssueCode
    field_path: str | None
    message: str


class DocumentExtraction(StrictModel):
    business_purposes: list[BusinessPurpose]
    quotation_header: QuotationHeader | None
    lines: list[QuotationLine]
    commercial_terms: CommercialTerms | None
    discounts: list[Discount]
    questionnaire_answers: list[QuestionnaireAnswer]
    supporting_document_facts: list[SupportingDocumentFact]
    issues: list[ExtractionIssue]
    document_notes: list[Fact] = Field(default_factory=list)
    group_pricing_observations: list[GroupPricingObservation] = Field(default_factory=list)
    historical_references: list[HistoricalReference] = Field(default_factory=list)
    amendment_observations: list[AmendmentObservation] = Field(default_factory=list)


class SourceLocation(BaseModel):
    text_line: int | None = None
    worksheet: str | None = None
    cells: str | None = None
    source_range: str | None = None
    pdf_page: int | None = None
    pdf_bbox: tuple[float, float, float, float] | None = None
    paragraph: int | None = None
    table: str | None = None
    heading_level: int | None = None
    heading_text: str | None = None
    image_region: tuple[int, int, int, int] | None = None
    email_message_reference: str | None = None


class SourceSegment(BaseModel):
    id: str
    text: str
    location: SourceLocation
    original_cell_value: str | None = None
    formula: str | None = None
    cached_value: str | None = None
    number_format: str | None = None
    currency_symbol: str | None = None
    hidden: bool = False
    cell_type: str | None = None


class WorkbookRow(BaseModel):
    number: int
    ids: list[str]
    hidden: bool = False
    header_candidate: bool = False


class WorkbookSheet(BaseModel):
    name: str
    visibility: str
    rows: list[WorkbookRow]
    tables: list[str]
    merged_ranges: list[str]


class ParsedSource(BaseModel):
    physical_format: PhysicalFormat
    segments: list[SourceSegment]
    issues: list[ExtractionIssue]
    sheets: list[WorkbookSheet] = Field(default_factory=list)
    pdf_pages: list[dict] = Field(default_factory=list)
    image_metadata: list[dict] = Field(default_factory=list)


class FieldEvidence(BaseModel):
    document_id: str
    field_path: str
    original_value: str | None
    source_excerpt: str | None
    segment_id: str | None
    location: SourceLocation | None
    validation_status: Literal["checked", "invalid", "unavailable"]
    original_cell_value: str | None = None
    cached_value: str | None = None
    number_format: str | None = None
    extraction_method: str | None = None
