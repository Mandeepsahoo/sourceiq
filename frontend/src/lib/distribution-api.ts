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
}

export interface ExtractionSource {
  id: string;
  name: string;
  sha256: string;
  physical_format: string;
  supported: boolean;
  status: string;
  history: ExtractionRun[];
  preview: {
    run_id: string;
    pdf_pages?: Array<{ page: number; status: string; width: number; height: number }>;
    extraction: { business_purposes: string[]; lines: QuotationLine[] } | null;
    issues: Array<{ code: string; field_path: string | null; message: string }>;
    evidence: Array<{
      field_path: string;
      original_value: string | null;
      source_excerpt: string | null;
      validation_status: "checked" | "invalid" | "unavailable";
      location: { text_line: number | null; worksheet: string | null; cells: string | null; source_range?: string | null;
        pdf_page?: number | null; pdf_bbox?: [number, number, number, number] | null; table?: string | null } | null;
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
}

interface IntakeResult { message_id: string; duplicate: boolean }

const scope = (event: string) => `/distribution/events/${event}`;
const published = (event: string, version: string) => `${scope(event)}/versions/${version}`;
const messagePath = (event: string, message: string) => `${scope(event)}/messages/${message}`;
const post = (data?: unknown): RequestInit => ({ method: "POST", body: data === undefined ? undefined : JSON.stringify(data) });

export const distributionApi = {
  extraction: (event: string, submission: string) =>
    request<ExtractionActivity>(`/distribution/events/${event}/responses/${submission}/extraction`),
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
