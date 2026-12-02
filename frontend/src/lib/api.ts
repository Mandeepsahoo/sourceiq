export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api";

export interface HealthStatus {
  status: string;
  database: string;
}

export interface SourcingEvent {
  id: string;
  title: string;
  status: string;
  created_at: string;
  has_rfx: boolean;
  has_published_rfx: boolean;
}

export interface DraftLine {
  line_code: string;
  description: string;
  specifications: string;
  requested_quantity: string | null;
  requested_uom: string | null;
  delivery_requirement: string | null;
  source_reference?: { filename: string; worksheet: string; row: number } | null;
}

export interface RequirementImportReport {
  filename: string;
  status: "imported" | "already_imported" | "requires_review" | "failed";
  detected_count: number;
  mapped_count: number;
  review_count: number;
  failed_count: number;
  excluded_count: number;
  imported_count: number;
  worksheet_rows: Record<string, number>;
  issues: string[];
  rows: Array<{
    worksheet: string;
    row: number;
    item_code: string | null;
    status: "mapped" | "requires_review" | "invalid" | "excluded";
    reason: string | null;
  }>;
}

export interface DraftQuestion {
  question_code: string;
  prompt: string;
  answer_type: string;
  mandatory: boolean;
  evidence_required?: boolean;
  evaluation_rule?: string;
}

export interface ProcurementBasis {
  quantity_period: "annual" | "contract" | "one_time";
  contract_months: number | null;
  broader_annual_quantity: string | null;
  quantities_are_estimates: boolean;
  allocations: Array<{ location: string; percent: string }>;
}

export interface ComposerAttachment {
  id: string;
  filename: string;
  size_bytes: number;
}

export interface RfxConversation {
  conversation_id: string;
  draft_revision: string;
  business_timezone: string;
  event: {
    id: string;
    title: string;
    objective: string;
    delivery_location: string;
  };
  version: {
    id: string;
    version_number: number;
    status: string;
    delivery_date: string | null;
    response_deadline: string | null;
    base_currency: string;
    commercial_terms: string;
    buyer_private_notes?: string;
    procurement_basis?: ProcurementBasis | null;
    unresolved_requirements?: string[];
  };
  line_items: DraftLine[];
  questionnaire: DraftQuestion[];
  messages: Array<{ id: string; role: string; content: string; attachments?: ComposerAttachment[] }>;
  staged_attachments?: ComposerAttachment[];
  field_provenance: Record<string, { source: string; confirmed: boolean; value?: string }>;
  pending_assumptions: Array<{
    field_key: string;
    source: string;
    confirmed: boolean;
    value?: string;
  }>;
  missing_required_fields: string[];
  turn_feedback?: {
    buyer_message_id: string;
    applied_fields: string[];
    rejected_changes: Array<{ field: string; label: string; reason: string }>;
  } | null;
  retry_message_id?: string | null;
  latest_reply?: { message: string; clarifying_questions: string[] };
  requirement_import?: RequirementImportReport | null;
  published_version?: number;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError("Could not reach the SourceIQ API. Check that the backend is running.", 0);
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as
      | { error?: { message?: string; details?: Array<{ field: string; message: string }> | null } }
      | null;
    throw new ApiError(
      body?.error?.details?.map((detail) => `${detail.field.replace(/^body\./, "").replaceAll("_", " ")} · ${detail.message}`).join("\n")
        || body?.error?.message || `The request failed (${response.status}).`,
      response.status,
    );
  }

  return response.status === 204 ? undefined as T : (await response.json()) as T;
}

export const sourceIqApi = {
  getHealth: () => request<HealthStatus>("/health"),
  listEvents: () => request<SourcingEvent[]>("/events"),
  getSavedEventRfx: (eventId: string) => request<RfxConversation>("/rfx/conversations/by-event/" + eventId),
  createEvent: (title: string) =>
    request<SourcingEvent>("/events", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  createRfxConversation: () =>
    request<RfxConversation>("/rfx/conversations", { method: "POST" }),
  getRfxConversation: (id: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}`),
  sendRfxMessage: (id: string, message: string, attachmentIds: string[], requestId: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}/messages`, {
      method: "POST",
      body: JSON.stringify({ message, attachment_ids: attachmentIds, request_id: requestId }),
    }),
  retryRfxMessage: (id: string, buyerMessageId: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}/messages/retry`, {
      method: "POST",
      body: JSON.stringify({ buyer_message_id: buyerMessageId }),
    }),
  updateRfxDraft: (id: string, patch: Record<string, unknown>, revision: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}/draft`, {
      method: "PATCH",
      headers: { "If-Match": JSON.stringify(revision) },
      body: JSON.stringify(patch),
    }),
  approveRfxAssumption: (id: string, fieldKey: string, revision: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}/assumptions/approve`, {
      method: "POST",
      headers: { "If-Match": JSON.stringify(revision) },
      body: JSON.stringify({ field_key: fieldKey }),
    }),
  publishRfx: (id: string, revision: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}/publish`, {
      method: "POST",
      headers: { "If-Match": JSON.stringify(revision) },
      body: JSON.stringify({ confirm: true }),
    }),
  stageRfxAttachment: (id: string, file: File, onProgress: (percent: number) => void) => new Promise<ComposerAttachment>((resolve, reject) => {
    const formData = new FormData();
    formData.append("file", file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}/rfx/conversations/${id}/attachments`);
    xhr.responseType = "json";
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.min(99, Math.round(event.loaded * 100 / event.total)));
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300 && xhr.response?.id) resolve(xhr.response as ComposerAttachment);
      else reject(new ApiError(xhr.response?.error?.message ?? `Upload failed (${xhr.status}). Retry or remove the file.`, xhr.status));
    };
    xhr.onerror = () => reject(new ApiError("The upload connection was interrupted. Retry or remove the file.", 0));
    xhr.ontimeout = () => reject(new ApiError("The upload timed out. Retry or remove the file.", 0));
    xhr.timeout = 60000;
    xhr.send(formData);
  }),
  removeRfxAttachment: async (id: string, attachmentId: string) => {
    const response = await fetch(`${API_BASE_URL}/rfx/conversations/${id}/attachments/${attachmentId}`, { method: "DELETE" });
    if (response.ok || response.status === 404) return;
    const body = await response.json().catch(() => null);
    throw new ApiError(body?.error?.message ?? "The attachment could not be removed. Try again.", response.status);
  },
};
