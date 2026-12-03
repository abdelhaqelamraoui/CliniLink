/**
 * HTTP client for the API Gateway. Every service is reached through the gateway, under /api/v1.
 *
 * The functions in lib/api/*.ts still return mock data: each one shows, in a TODO, the
 * apiFetch() call it will make. To connect a function, replace its body with that call.
 */

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080/api/v1";
export const WS_BASE_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8080/api/v1/ws";

/** RFC 7807 Problem Details, the error format of every service. */
export interface Problem {
  type: string;
  title: string;
  status: number;
  code: string;
  detail?: string | null;
  instance?: string;
  correlation_id?: string;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly correlationId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

interface ApiRequest extends Omit<RequestInit, "body"> {
  body?: unknown;
  /** Keycloak access token. TODO(auth): read it from the session instead of passing it in. */
  token?: string;
  /** Sent as Idempotency-Key, so a retried booking or cancellation has no second effect. */
  idempotencyKey?: string;
  /** Milliseconds before the request is aborted (outcome then unknown: see ApiError code TIMEOUT). */
  timeoutMs?: number;
}

export async function apiFetch<T>(path: string, { body, token, idempotencyKey, timeoutMs = 10_000, headers, ...init }: ApiRequest = {}): Promise<T> {
  const correlationId = crypto.randomUUID();
  const requestHeaders = new Headers(headers);
  requestHeaders.set("Accept", "application/json");
  requestHeaders.set("X-Correlation-ID", correlationId);
  if (body !== undefined) requestHeaders.set("Content-Type", "application/json");
  if (token) requestHeaders.set("Authorization", `Bearer ${token}`);
  if (idempotencyKey) requestHeaders.set("Idempotency-Key", idempotencyKey);

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: requestHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch {
    // No answer: the request may or may not have been applied. Callers check the status again.
    throw new ApiError(0, "TIMEOUT", "No response from the server.", correlationId);
  }

  if (!response.ok) {
    const problem = (await response.json().catch(() => null)) as Problem | null;
    throw new ApiError(
      response.status,
      problem?.code ?? "HTTP_ERROR",
      problem?.detail ?? problem?.title ?? response.statusText,
      problem?.correlation_id ?? correlationId,
    );
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** Placeholder for a network call: resolves with a copy of the data after a short delay. */
export function mock<T>(data: T, delayMs = 250): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(structuredClone(data)), delayMs));
}

/** Placeholder for a failing call, with the error the real service would return. */
export function mockError(status: number, code: string, message: string, delayMs = 250): Promise<never> {
  return new Promise((_, reject) => setTimeout(() => reject(new ApiError(status, code, message)), delayMs));
}
