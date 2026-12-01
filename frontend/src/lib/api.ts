const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api";

export interface HealthStatus {
  status: string;
  database: string;
}

export interface SourcingEvent {
  id: string;
  title: string;
  status: string;
  created_at: string;
}

export interface DraftLine {
  line_code: string;
  description: string;
  specifications: string;
  requested_quantity: string | null;
  requested_uom: string | null;
  delivery_requirement: string | null;
}

export interface DraftQuestion {
  question_code: string;
  prompt: string;
  answer_type: string;
  mandatory: boolean;
}

export interface RfxConversation {
  conversation_id: string;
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
  };
  line_items: DraftLine[];
  questionnaire: DraftQuestion[];
  messages: Array<{ id: string; role: string; content: string }>;
  field_provenance: Record<string, { source: string; confirmed: boolean; value?: string }>;
  pending_assumptions: Array<{
    field_key: string;
    source: string;
    confirmed: boolean;
    value?: string;
  }>;
  missing_required_fields: string[];
  latest_reply?: { message: string; clarifying_questions: string[] };
  import_clarifying_questions?: string[];
  imported_filename?: string;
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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError("Could not reach the SourceIQ API. Check that the backend is running.", 0);
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as
      | { error?: { message?: string } }
      | null;
    throw new ApiError(
      body?.error?.message ?? `The request failed (${response.status}).`,
      response.status,
    );
  }

  return (await response.json()) as T;
}

export const sourceIqApi = {
  getHealth: () => request<HealthStatus>("/health"),
  listEvents: () => request<SourcingEvent[]>("/events"),
  createEvent: (title: string) =>
    request<SourcingEvent>("/events", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  createRfxConversation: () =>
    request<RfxConversation>("/rfx/conversations", { method: "POST" }),
  getRfxConversation: (id: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}`),
  sendRfxMessage: (id: string, message: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}/messages`, {
      method: "POST",
      body: JSON.stringify({ message }),
    }),
  updateRfxDraft: (id: string, patch: Record<string, unknown>) =>
    request<RfxConversation>(`/rfx/conversations/${id}/draft`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  approveRfxAssumption: (id: string, fieldKey: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}/assumptions/approve`, {
      method: "POST",
      body: JSON.stringify({ field_key: fieldKey }),
    }),
  publishRfx: (id: string) =>
    request<RfxConversation>(`/rfx/conversations/${id}/publish`, {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    }),
  importRfxSpreadsheet: async (id: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    let response: Response;
    try {
      response = await fetch(`${API_BASE_URL}/rfx/conversations/${id}/import`, {
        method: "POST",
        body: formData,
      });
    } catch {
      throw new ApiError("Could not reach the SourceIQ API. Check that the backend is running.", 0);
    }
    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as
        | { error?: { message?: string } }
        | null;
      throw new ApiError(body?.error?.message ?? `The request failed (${response.status}).`, response.status);
    }
    return (await response.json()) as RfxConversation;
  },
};
