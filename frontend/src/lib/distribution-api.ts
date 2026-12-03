import { API_BASE_URL, request } from "@/lib/api";

export interface Supplier {
  id: string;
  vendor_code: string;
  display_name: string;
  city: string;
  region: string;
  active: boolean;
}

export interface IssuedVersion {
  id: string;
  version_number: number;
  title: string;
  status: string;
  published_at: string;
  response_deadline: string | null;
  predecessor_id: string | null;
  revision_reason: string | null;
}

export interface IssuedRequirements extends IssuedVersion {
  objective: string;
  delivery_location: string;
  delivery_date: string | null;
  base_currency: string;
  commercial_terms: string;
  quantity_basis?: {
    quantity_period: "annual" | "contract" | "one_time";
    contract_months: number | null;
    quantities_are_estimates: boolean;
    allocations: Array<{ location: string; percent: string }>;
    totals: Array<{ unit: string; quotation_quantity: string; estimated_contract_quantity: string | null }>;
  } | null;
  lines: Array<{ id: string; line_code: string; description: string; specifications: string; quantity: string | null; uom: string; delivery_requirement: string }>;
  questionnaire: Array<{ question_code: string; prompt: string; answer_type: string; mandatory: boolean; evidence_required: boolean; evaluation_rule: string }>;
}

export interface VersionList {
  title: string;
  has_draft: boolean;
  versions: IssuedVersion[];
}

export interface Preview {
  vendor_id: string;
  supplier: string;
  sender: string;
  recipient: string;
  subject: string;
  body: string;
  filenames: string[];
}

export interface Invitation {
  id: string;
  vendor_id: string;
  supplier: string;
  participation: "awaiting_response" | "acknowledged" | "declined" | "received" | "dispatch_failed";
  dispatch_attempts: number;
  dispatch_error: string | null;
  simulated_sent_at: string | null;
  outbox_id: string | null;
  response_count: number;
  can_simulate: boolean;
}

export interface SupplierMessage {
  id: string;
  event_id: string;
  version_id: string;
  version_number: number;
  vendor_id: string | null;
  vendor_name: string | null;
  submission_id: string | null;
  revision_number: number | null;
  in_reply_to_id: string | null;
  subject: string;
  sender: string;
  recipient: string;
  transport: string;
  direction: "inbound" | "outbound";
  created_at: string;
  document_count: number;
  late: boolean;
  older_version: boolean;
  processing_status: string;
}

export interface SupplierDocument {
  id: string;
  original_filename: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  role: string;
  duplicate: boolean;
}

export interface SupplierMessageDetail extends SupplierMessage {
  body: string;
  documents: SupplierDocument[];
  history: SupplierMessage[];
  source_message_id: string | null;
  audit_actions: string[];
  intake_status: "completed" | "needs_review" | null;
  quotation_validation_status: "pending" | null;
  supplier_qualification_status: "pending" | null;
}

export interface DistributionWorkspace {
  requirements: IssuedRequirements;
  fixture_issue: string | null;
  supplier_release_issue?: string | null;
  invitations: Invitation[];
  messages: SupplierMessage[];
  received_count: number;
  unmatched_count: number;
  late_count: number;
}

export interface ExtractionRun {
  id: string;
  status: string;
  model: string | null;
  parser_version: string;
  schema_version: string;
  prompt_version: string;
  queued_at: string;
  started_at: string | null;
  completed_at: string | null;
  diagnostic: string | null;
  completed_batches: number | null;
  total_batches: number | null;
}

export interface QuotationFact {
  raw_value: string | null;
  status: string;
}

export interface QuotationLine {
  raw_description: QuotationFact | null;
  supplier_item_code: QuotationFact | null;
  referenced_buyer_sku: QuotationFact | null;
  quoted_price: QuotationFact | null;
  original_currency: QuotationFact | null;
  original_pricing_unit: QuotationFact | null;
  pricing_basis_quantity: QuotationFact | null;
  pricing_basis_unit: QuotationFact | null;
  offered_quantity: QuotationFact | null;
  minimum_order_quantity: QuotationFact | null;
  lead_time: QuotationFact | null;
  item_discount?: QuotationFact | null;
  conditions?: QuotationFact | null;
  freight?: QuotationFact | null;
  taxes?: QuotationFact | null;
  validity?: QuotationFact | null;
}

export interface ExtractionSource {
  id: string;
  name: string;
  sha256: string;
  physical_format: string;
  role: string;
  supported: boolean;
  status: string;
  history: ExtractionRun[];
  preview: {
    run_id: string;
    pdf_pages?: Array<{ page: number; status: string; width: number; height: number }>;
    image_metadata?: Array<{ width: number; height: number; exif_orientation: number; color_mode: string; preprocessing: string }>;
    extraction: { business_purposes: string[]; lines: QuotationLine[];
      commercial_terms: Record<string, QuotationFact | null> | null;
      discounts: Array<{ discount_type: QuotationFact | null; value: QuotationFact | null; applicability: QuotationFact | null; threshold_quantity: QuotationFact | null; threshold_amount: QuotationFact | null; original_wording: QuotationFact | null }>;
      questionnaire_answers: Array<{ candidate_buyer_question_code: string | null; mapping_status: string; answer_status: string }>;
      group_pricing_observations: Array<{ product_group: QuotationFact | null; quoted_price: QuotationFact | null; original_currency: QuotationFact | null; pricing_unit: QuotationFact | null }>;
      historical_references: Array<{ reference_type: string; resolution_status: string; reference_wording: QuotationFact | null }>;
      amendment_observations: Array<{ precedence: string; amended_field: QuotationFact | null; replacement_value: QuotationFact | null }>;
      supporting_document_facts: Array<{ document_type: QuotationFact | null; information: QuotationFact | null; expires_on: QuotationFact | null }>;
    } | null;
    issues: Array<{ code: string; field_path: string | null; message: string }>;
    evidence: Array<{
      field_path: string;
      original_value: string | null;
      source_excerpt: string | null;
      validation_status: "checked" | "invalid" | "unavailable";
      location: { text_line: number | null; worksheet: string | null; cells: string | null; source_range?: string | null;
        pdf_page?: number | null; pdf_bbox?: [number, number, number, number] | null; table?: string | null;
        paragraph?: number | null; heading_text?: string | null; image_region?: [number, number, number, number] | null } | null;
      extraction_method?: string | null;
      original_cell_value?: string | null;
      cached_value?: string | null;
      number_format?: string | null;
    }>;
  } | null;
}

export interface ExtractionActivity {
  status: string;
  sources: ExtractionSource[];
  cross_document_variances: Array<{ field: string; status: string; observations: Array<{ source_id: string; source_name: string; value: string }>; message: string }>;
}

export interface SkuMappingCandidate {
  rfx_line_id: string;
  line_code: string;
  score: number;
  matching_attributes: string[];
  specification_conflicts: string[];
}

export interface SkuMappingDecisionHistory {
  action: "confirm" | "reject";
  previous_rfx_line_id: string | null;
  selected_rfx_line_id: string | null;
  reason: string;
  actor: string;
  created_at: string;
}

export interface SkuMappingLine {
  id: string;
  source_run_id: string;
  line_index: number;
  source_identifier: string | null;
  source_description: string | null;
  raw_price: string | null;
  status: string;
  suggested_rfx_line_id: string | null;
  confirmed_rfx_line_id: string | null;
  candidates: SkuMappingCandidate[];
  rationale: string;
  evidence_status: string;
  decision_reason: string | null;
  history: SkuMappingDecisionHistory[];
}

export interface SkuMappingWorkspace {
  source_run_id: string;
  canonical_lines: Array<{ id: string; line_code: string; description: string; specifications: string }>;
  mappings: SkuMappingLine[];
  not_quoted_line_codes: string[];
}

export interface QuoteNormalizationResult {
  state: "ready" | "blocked";
  source_amount: string | null;
  source_currency: string | null;
  source_basis: string | null;
  target_uom: string;
  conversion_factor: string | null;
  conversion_source: string | null;
  fx_rate_target_per_source: string | null;
  fx_as_of: string | null;
  gross_normalized_unit_rate: string | null;
  line_discount_percent_applied: string | null;
  line_discount_amount_per_unit: string | null;
  normalized_unit_rate: string | null;
  freight_normalized_amount_per_unit: string | null;
  pre_tax_landed_unit_rate: string | null;
  extended_amount: string | null;
  pre_tax_landed_extended_amount: string | null;
  comparison_basis: string;
  blockers: string[];
  excluded_terms: string[];
  calculation_version: string;
}

export interface NormalizationWorkspace {
  source_run_id: string;
  base_currency: string;
  items: Array<{ line_index: number; mapping_status: string; mapping_id: string | null;
    result: QuoteNormalizationResult; snapshot_id: string | null; applied_term_decision_id: string | null }>;
}

export interface QuoteFieldCorrection {
  id: string;
  source_run_id: string;
  line_index: number;
  field_name: "quoted_price" | "original_currency" | "pricing_basis";
  original_value: string | null;
  prior_corrected_value: string | null;
  corrected_value: string;
  reason: string;
  actor: string;
  created_at: string;
}

export interface CommercialTermObservation {
  id: string | null; field_path: string; raw_value: string | null; source_status: string;
  evidence_status: "checked" | "review_required"; action: "accept" | "reject" | "defer" | null;
  scope: "line" | "product_group" | "quotation" | "supplier" | "unknown" | null;
  applicability: string | null; application: { operation: "line_percentage_discount"; rate_percent: string } | { operation: "line_minimum_order_quantity"; quantity: string; uom: string } | { operation: "line_freight_per_unit"; amount: string; currency: string; uom: string } | null;
  reason: string | null; actor: string | null; created_at: string | null;
}
export interface CommercialTermWorkspace { source_run_id: string; terms: CommercialTermObservation[] }

export interface QualificationWorkspace {
  source_run_id: string;
  submission_id: string;
  status: "pass" | "fail" | "pending" | "not_required";
  criteria: Array<{ question_id: string; question_code: string; mandatory: boolean;
    evidence_required: boolean; outcome: "pass" | "fail" | "pending" | null; reason: string }>;
  questions: Array<{ id: string; question_code: string; prompt: string; mandatory: boolean; evidence_required: boolean }>;
  answers: Array<{ answer_index: number; answer_text: string | null; question_reference: string | null;
    suggested_question_code: string | null; mapping_status: string; evidence_checked: boolean;
    decision: "pass" | "fail" | "pending" | null; decision_reason: string | null }>;
}

export interface ComparisonOffer {
  vendor_id: string; vendor_name: string; vendor_code: string;
  status: "ready" | "blocked" | "needs_review" | "not_quoted" | "not_assessed" | "multiple_sources";
  raw_amounts: string[]; gross_normalized_unit_rate: string | null; line_discount_percent_applied: string | null;
  line_discount_amount_per_unit: string | null; minimum_order_quantity: string | null; minimum_order_quantity_status: "accepted" | "not_stated" | "not_applicable" | "review_required" | "not_assessed" | "not_required";
  normalized_unit_rate: string | null; estimated_line_amount: string | null;
  freight_normalized_amount_per_unit: string | null; pre_tax_landed_unit_rate: string | null; pre_tax_landed_estimated_line_amount: string | null;
  base_currency: string; qualification_status: "pass" | "fail" | "pending" | "not_required";
  eligible_for_award: boolean; blockers: string[]; excluded_terms: string[];
  source_run_ids: string[]; normalization_snapshot_ids: string[]; correction_ids: string[];
}

export interface ComparisonData {
  event_id: string; version_id: string; rfx_title: string; base_currency: string;
  calculation_version: string; scope: string;
  delivery_allocations: Array<{ location: string; percent: string }>;
  suppliers: Array<{ vendor_id: string; vendor_name: string; vendor_code: string; submission_id: string | null; message_id: string | null;
    response_status: "received" | "no_response"; revision_number: number | null;
    qualification_status: "pass" | "fail" | "pending" | "not_required"; ready_line_count: number;
    eligible_line_count: number; total_line_count: number; known_partial_amount: string | null;
    complete_estimated_amount: string | null; base_currency: string;
    delivery_coverage: Array<{ location: string; outcome: "covered" | "not_covered" | "review_required" | "not_assessed"; decision_id: string | null; source_run_id: string | null; raw_source_value: string | null; reason: string | null }> }>;
  lines: Array<{ rfx_line_id: string; line_code: string; description: string; requested_quantity: string | null;
    requested_uom: string; offers: ComparisonOffer[] }>;
  source_run_ids: string[]; normalization_snapshot_ids: string[]; qualification_snapshot_ids: string[];
}

export interface ComparisonSnapshotRead {
  snapshot_id: string; fingerprint: string; calculation_version: string; data: ComparisonData;
}

export interface AnalystTurn { id: string; role: "user" | "assistant"; content: string; status: string; created_at: string; tool_result?: Record<string, unknown> | null }
export interface AnalystConversation { id: string; comparison_snapshot_id: string; created_at: string; messages: AnalystTurn[] }
export interface AwardScenario { id: string; event_id: string; snapshot_id: string; strategy: string; calculation_version: string; completeness: "complete" | "partial"; total_cost: string | null; currency: string; blockers: string[]; excluded_terms: string[]; excluded_offers: Array<{ line_code: string; vendor_id: string; vendor_code: string; delivery_location: string | null; offer_status: string; qualification_status: string; reasons: string[] }>; allocations: Array<{ rfx_line_id: string; line_code: string; vendor_id: string; vendor_code: string; unit_rate: string; quantity: string; estimated_cost: string; status: string; delivery_location: string | null; site_quantities: Array<{ location: string; percentage: string; quantity: string; supplier_coverage: "covered" | "not_covered" | "review_required" | "not_assessed" }> }>; approval_status: string; approved_by: string | null; approved_at: string | null }
export interface DeliveryCoverageWorkspace { submission_id: string; source_run_id: string; locations: Array<{ location: string; percentage: string; raw_source_value: string | null; evidence_status: string; outcome: "covered" | "not_covered" | "review_required"; decision_id: string | null; source_run_id: string; reason: string | null }> }

interface IntakeResult { message_id: string; duplicate: boolean }

const scope = (event: string) => `/distribution/events/${event}`;
const published = (event: string, version: string) => `${scope(event)}/versions/${version}`;
const messagePath = (event: string, message: string) => `${scope(event)}/messages/${message}`;
const post = (data?: unknown): RequestInit => ({ method: "POST", body: data === undefined ? undefined : JSON.stringify(data) });

export const distributionApi = {
  extraction: (event: string, submission: string) =>
    request<ExtractionActivity>(`/distribution/events/${event}/responses/${submission}/extraction`),
  skuMappings: (event: string, submission: string, sourceRun: string) =>
    request<SkuMappingWorkspace>(`/distribution/events/${event}/responses/${submission}/sku-mappings/${sourceRun}`),
  proposeSkuMappings: (event: string, submission: string, sourceRun: string) =>
    request<SkuMappingWorkspace>(`/distribution/events/${event}/responses/${submission}/sku-mappings/${sourceRun}`, post()),
  proposeSemanticSkuMappings: (event: string, submission: string, sourceRun: string) =>
    request<SkuMappingWorkspace>(`/distribution/events/${event}/responses/${submission}/sku-mappings/${sourceRun}/semantic`, post()),
  decideSkuMapping: (event: string, submission: string, sourceRun: string, lineIndex: number,
    action: "confirm" | "reject", reason: string, rfxLineId?: string) =>
    request<SkuMappingLine>(`/distribution/events/${event}/responses/${submission}/sku-mappings/${sourceRun}/${lineIndex}/decision`,
      post({ action, reason, rfx_line_id: rfxLineId })),
  normalizeQuoteLines: (event: string, submission: string, sourceRun: string,
    fxAssumptions: Array<{ line_index: number; target_per_source: string; as_of: string; reason: string }>) =>
    request<NormalizationWorkspace>(`/distribution/events/${event}/responses/${submission}/normalizations/${sourceRun}`,
      post({ fx_assumptions: fxAssumptions })),
  correctQuoteField: (event: string, submission: string, sourceRun: string, lineIndex: number,
    fieldName: QuoteFieldCorrection["field_name"], correctedValue: string, reason: string) =>
    request<QuoteFieldCorrection>(`/distribution/events/${event}/responses/${submission}/quote-review/${sourceRun}/corrections`,
      post({ line_index: lineIndex, field_name: fieldName, corrected_value: correctedValue, reason })),
  quoteCorrections: (event: string, submission: string, sourceRun: string) =>
    request<QuoteFieldCorrection[]>(`/distribution/events/${event}/responses/${submission}/quote-review/${sourceRun}/corrections`),
  commercialTerms: (event: string, submission: string, sourceRun: string) =>
    request<CommercialTermWorkspace>(`/distribution/events/${event}/responses/${submission}/commercial-terms/${sourceRun}`),
  deliveryCoverage: (event: string, submission: string, sourceRun: string) =>
    request<DeliveryCoverageWorkspace>(`/distribution/events/${event}/responses/${submission}/delivery-coverage/${sourceRun}`),
  decideDeliveryCoverage: (event: string, submission: string, sourceRun: string, locationIndex: number,
    outcome: "covered" | "not_covered" | "defer", reason: string) =>
    request<DeliveryCoverageWorkspace>(`/distribution/events/${event}/responses/${submission}/delivery-coverage/${sourceRun}/${locationIndex}`,
      post({ outcome, reason })),
  decideCommercialTerm: (event: string, submission: string, sourceRun: string, fieldPath: string,
    action: "accept" | "reject" | "defer", scope: NonNullable<CommercialTermObservation["scope"]>, applicability: string, reason: string,
    application?: { operation: "line_percentage_discount"; rate_percent: string } | { operation: "line_minimum_order_quantity"; quantity: string; uom: string } | { operation: "line_freight_per_unit"; amount: string; currency: string; uom: string }) =>
    request<CommercialTermWorkspace>(`/distribution/events/${event}/responses/${submission}/commercial-terms/${sourceRun}/decisions`,
      post({ field_path: fieldPath, action, scope, applicability, reason, application })),
  qualification: (event: string, submission: string, sourceRun: string) =>
    request<QualificationWorkspace>(`/distribution/events/${event}/responses/${submission}/qualification/${sourceRun}`),
  decideQualificationAnswer: (event: string, submission: string, sourceRun: string, answerIndex: number,
    questionCode: string, outcome: "pass" | "fail" | "pending", reason: string) =>
    request<QualificationWorkspace>(`/distribution/events/${event}/responses/${submission}/qualification/${sourceRun}/answers/${answerIndex}`,
      post({ question_code: questionCode, outcome, reason })),
  createComparison: (event: string, version: string) =>
    request<ComparisonSnapshotRead>(`${published(event, version)}/comparison`, post()),
  analystConversations: (event: string, version: string, snapshot: string) =>
    request<AnalystConversation[]>(`${published(event, version)}/analyst/conversations?comparison_snapshot_id=${encodeURIComponent(snapshot)}`),
  createAnalystConversation: (event: string, version: string, snapshot: string) =>
    request<AnalystConversation>(`${published(event, version)}/analyst/conversations`, post({ comparison_snapshot_id: snapshot })),
  askAnalyst: (event: string, version: string, conversation: string, question: string) =>
    request<{ message: AnalystTurn; analysis_run_id: string; comparison_snapshot_id: string }>(`${published(event, version)}/analyst/conversations/${conversation}/messages`, post({ question })),
  createAwardScenario: (event: string, version: string, snapshot: string, strategy: "single_supplier" | "lowest_eligible_per_line" | "lowest_eligible_per_location") =>
    request<AwardScenario>(`${published(event, version)}/comparison/${snapshot}/award-scenarios`, post({ strategy })),
  awardScenarios: (event: string, version: string, snapshot: string) =>
    request<AwardScenario[]>(`${published(event, version)}/comparison/${snapshot}/award-scenarios`),
  approveAwardScenario: (event: string, version: string, snapshot: string, scenario: string, reason: string) =>
    request<AwardScenario>(`${published(event, version)}/comparison/${snapshot}/award-scenarios/${scenario}/approve`, post({ reason })),
  comparisonExportUrl: (event: string, version: string, snapshotId: string) =>
    `${API_BASE_URL}${published(event, version)}/comparison/${snapshotId}/export.csv`,
  awardScenarioExportUrl: (event: string, version: string, snapshotId: string, scenarioId: string) =>
    `${API_BASE_URL}${published(event, version)}/comparison/${snapshotId}/award-scenarios/${scenarioId}/export`,
  startExtraction: (event: string, submission: string, sourceId?: string, predecessorRunId?: string) =>
    request<ExtractionRun[]>(`/distribution/events/${event}/responses/${submission}/extraction`,
      post({ source_id: sourceId, predecessor_run_id: predecessorRunId })),
  versions: (event: string) => request<VersionList>(`${scope(event)}/versions`),
  vendors: () => request<Supplier[]>("/distribution/vendors"),
  workspace: (event: string, version: string) => request<DistributionWorkspace>(published(event, version)),
  preview: (event: string, version: string, vendors: string[]) =>
    request<Preview[]>(`${published(event, version)}/invitations/preview`, post({ vendor_ids: vendors })),
  dispatch: (event: string, version: string, vendors: string[]) =>
    request<{ sent: number; already_sent: number; failures?: { vendor_id: string; reason: string }[] }>(`${published(event, version)}/invitations/dispatch`, post({ vendor_ids: vendors, confirm_simulated_dispatch: true })),
  beginRevision: (event: string, version: string, reason: string) =>
    request<{ event_id: string }>(`${published(event, version)}/revision`, post({ reason })),
  openDemo: () => request<{ event_id: string }>("/distribution/demo/open", post()),
  inbox: (offset: number, limit = 30) => request<{ messages: SupplierMessage[]; total: number }>(`/distribution/inbox?offset=${offset}&limit=${limit}`),
  message: (event: string, message: string) => request<SupplierMessageDetail>(messagePath(event, message)),
  documentUrl: (event: string, message: string, documentId: string) =>
    `${API_BASE_URL}${messagePath(event, message)}/documents/${documentId}`,
  documentPageUrl: (event: string, message: string, documentId: string, page: number) =>
    `${API_BASE_URL}${messagePath(event, message)}/documents/${documentId}/pages/${page}`,
  participation: (event: string, version: string, invitation: string, status: Invitation["participation"]) =>
    request<void>(`${published(event, version)}/invitations/${invitation}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  simulate: (event: string, version: string, vendorId?: string) =>
    request<IntakeResult[]>(`${published(event, version)}/responses/simulate`, post({ vendor_id: vendorId })),
  receive: (event: string, version: string, form: FormData) =>
    request<IntakeResult>(`${published(event, version)}/responses`, { method: "POST", body: form }),
  associate: (event: string, message: string, version: string, vendor: string, predecessor?: string) =>
    request<IntakeResult>(`${messagePath(event, message)}/associate`, {
      method: "PATCH", body: JSON.stringify({ version_id: version, vendor_id: vendor, predecessor_id: predecessor }),
    }),
};
