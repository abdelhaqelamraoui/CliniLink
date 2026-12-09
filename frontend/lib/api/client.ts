/**
 * HTTP client for the API Gateway. Every service is reached through the gateway, under /api/v1.
 *
 * - On the server (Server Components, Route Handlers): calls the gateway directly, with the
 *   session's access token (API_GATEWAY_URL, e.g. http://api-gateway:8000/api/v1 in Docker).
 * - In the browser: calls /api/gateway/... on this site, which adds the token kept in the
 *   httpOnly session cookie and forwards to the gateway (app/api/gateway/[...path]/route.ts).
 *   The token never reaches the browser.
 *
 * Functions in lib/api/*.ts whose service is not built yet still return mock data: each one
 * shows, in a TODO, the apiFetch() call it will make. To connect one, replace its body with it.
 */

/** Gateway base URL as seen from the Next.js server. */
export const API_GATEWAY_URL = process.env.API_GATEWAY_URL ?? "http://localhost:8090/api/v1";
/** Same-origin route that forwards browser calls to the gateway. */
export const BROWSER_API_BASE = "/api/gateway";
/** Live queues: the browser connects to the gateway's public WebSocket route directly. */
export const WS_BASE_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8090/api/v1/ws";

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
  /** Keycloak access token, used on the server only (in the browser /api/gateway adds it). */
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
  const onServer = typeof window === "undefined";
  if (token && onServer) requestHeaders.set("Authorization", `Bearer ${token}`);
  if (idempotencyKey) requestHeaders.set("Idempotency-Key", idempotencyKey);

  let response: Response;
  try {
    response = await fetch(`${onServer ? API_GATEWAY_URL : BROWSER_API_BASE}${path}`, {
      cache: "no-store",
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
