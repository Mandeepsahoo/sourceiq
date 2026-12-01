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
};
