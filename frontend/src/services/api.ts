import { readCookie } from "@/lib/utils";

export const API_BASE = import.meta.env.VITE_API_BASE ?? "/api/v1";
export const CSRF_COOKIE = "accessgrid_csrf";
export const CSRF_HEADER = "X-CSRF-Token";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  requestId: string | null;

  constructor(message: string, status: number, code: string, details?: unknown, requestId?: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId ?? null;
  }
}

let csrfPromise: Promise<string> | null = null;

export async function ensureCsrf(): Promise<string> {
  const existing = readCookie(CSRF_COOKIE);
  if (existing) return existing;
  if (!csrfPromise) {
    csrfPromise = fetch(`${API_BASE}/auth/csrf`, { credentials: "include" })
      .then(async (response) => {
        if (!response.ok) {
          throw new ApiError("Could not obtain CSRF token", response.status, "CSRF_BOOTSTRAP_FAILED");
        }
        const data = (await response.json()) as { csrf_token: string };
        return readCookie(CSRF_COOKIE) ?? data.csrf_token;
      })
      .finally(() => {
        csrfPromise = null;
      });
  }
  return csrfPromise;
}

type QueryValue = string | number | boolean | null | undefined;

interface ApiOptions extends Omit<RequestInit, "body"> {
  query?: Record<string, QueryValue>;
  body?: unknown;
  rawBody?: BodyInit;
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const url = `${API_BASE}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const serialized = params.toString();
  return serialized ? `${url}?${serialized}` : url;
}

export async function apiFetch<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  let body: BodyInit | undefined = options.rawBody;
  if (options.body !== undefined) {
    if (options.body instanceof FormData) {
      body = options.body;
    } else {
      headers.set("Content-Type", "application/json");
      body = JSON.stringify(options.body);
    }
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const token = await ensureCsrf();
    headers.set(CSRF_HEADER, token);
  }
  const { query, body: _body, rawBody: _rawBody, ...requestOptions } = options;
  const response = await fetch(buildUrl(path, query), {
    ...requestOptions,
    method,
    headers,
    body,
    credentials: "include",
  });
  if (response.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("accessgrid:unauthorized"));
  }
  if (!response.ok) {
    let code = `HTTP_${response.status}`;
    let message = response.statusText || "Request failed";
    let details: unknown = null;
    let requestId: string | null = response.headers.get("X-Request-ID");
    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("application/json")) {
      try {
        const payload = (await response.json()) as {
          error?: { code?: string; message?: string; details?: unknown; request_id?: string };
        };
        if (payload.error) {
          code = payload.error.code ?? code;
          message = payload.error.message ?? message;
          details = payload.error.details ?? null;
          requestId = payload.error.request_id ?? requestId;
        }
      } catch {
        /* keep fallback */
      }
    }
    throw new ApiError(message, response.status, code, details, requestId);
  }
  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }
  throw new ApiError("The service returned an unexpected response. Check the API connection.", response.status, "INVALID_RESPONSE");
}

export async function apiFetchBlob(path: string, options: ApiOptions = {}): Promise<Blob> {
  const headers = new Headers(options.headers);
  const { query, body: _body, rawBody: _rawBody, ...requestOptions } = options;
  const response = await fetch(buildUrl(path, query), {
    ...requestOptions,
    headers,
    credentials: "include",
  });
  if (!response.ok) {
    throw new ApiError("Download failed", response.status, `HTTP_${response.status}`);
  }
  return response.blob();
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong";
}

export function errorDetails(error: unknown): string[] {
  if (!(error instanceof ApiError)) return [];
  const details = error.details;
  if (Array.isArray(details)) {
    return details.map((item) =>
      typeof item === "object" && item && "message" in item
        ? String((item as { message: unknown }).message)
        : String(item),
    );
  }
  return [];
}
