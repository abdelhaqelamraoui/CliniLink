/**
 * Keycloak tokens on the Next.js server (never sent to the browser's JavaScript).
 *
 * Sign-in is OpenID Connect, authorization code + PKCE, with the public client "clinilink-web":
 *   /api/auth/login     asks the gateway (user-auth-service) for Keycloak's login URL, redirects there
 *   /api/auth/callback  exchanges the code for tokens and stores them in httpOnly cookies
 *   /api/auth/logout    ends the Keycloak session through the gateway and clears the cookies
 * The access token lives 5 minutes; proxy.ts and /api/gateway refresh it with the refresh token.
 *
 * Server-only: imported by Route Handlers, proxy.ts and lib/auth/session.ts.
 */

import type { Role, User } from "../api/types";

export const ACCESS_COOKIE = "clinilink_at";
export const REFRESH_COOKIE = "clinilink_rt";
/** Short-lived state of a sign-in in progress (state, PKCE verifier, where to go back). */
export const LOGIN_COOKIE = "clinilink_login";

const CLIENT_ID = "clinilink-web";
const REALM = "clinilink";
/** Keycloak as reached from this server (http://keycloak:8080 in Docker). */
const KEYCLOAK_INTERNAL_URL = process.env.KEYCLOAK_INTERNAL_URL ?? "http://localhost:8080";
const TOKEN_URL = `${KEYCLOAK_INTERNAL_URL}/realms/${REALM}/protocol/openid-connect/token`;

/** Public address of this site; Keycloak sends the browser back to it after sign-in. */
export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";
export const CALLBACK_URL = `${SITE_URL}/api/auth/callback`;

/** Refresh this many seconds before the access token expires. */
const EXPIRY_MARGIN_SECONDS = 30;

export interface Tokens {
  access_token: string;
  refresh_token: string;
  /** Seconds the refresh token stays valid. */
  refresh_expires_in?: number;
}

export interface Claims {
  sub: string;
  exp: number;
  email?: string;
  given_name?: string;
  family_name?: string;
  realm_access?: { roles?: string[] };
}

/**
 * Reads the token's claims WITHOUT checking its signature. Only for display and page routing:
 * the gateway and the services check the signature on every API call.
 */
export function readClaims(token: string): Claims | null {
  try {
    const payload = token.split(".")[1];
    return JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as Claims;
  } catch {
    return null;
  }
}

/** Highest first: a user holding several realm roles gets the strongest one. */
const ROLES: Role[] = ["SUPER_ADMIN", "ADMIN", "STAFF", "DOCTOR", "PATIENT"];

export function userFromClaims(claims: Claims): User | null {
  const held = claims.realm_access?.roles ?? [];
  const role = ROLES.find((r) => held.includes(r));
  if (!role) return null;
  return {
    id: claims.sub,
    role,
    firstName: claims.given_name ?? "",
    lastName: claims.family_name ?? "",
    email: claims.email ?? "",
  };
}

export function isFresh(token: string | undefined): token is string {
  const exp = token ? readClaims(token)?.exp : undefined;
  return exp !== undefined && exp - EXPIRY_MARGIN_SECONDS > Date.now() / 1000;
}

async function tokenRequest(form: Record<string, string>): Promise<Tokens | null> {
  try {
    const response = await fetch(TOKEN_URL, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: CLIENT_ID, ...form }),
      cache: "no-store",
      signal: AbortSignal.timeout(5_000),
    });
    return response.ok ? ((await response.json()) as Tokens) : null;
  } catch {
    return null;
  }
}

export const exchangeCode = (code: string, verifier: string) =>
  tokenRequest({ grant_type: "authorization_code", code, code_verifier: verifier, redirect_uri: CALLBACK_URL });

export const refreshTokens = (refreshToken: string) =>
  tokenRequest({ grant_type: "refresh_token", refresh_token: refreshToken });

const cookieBase = {
  httpOnly: true,
  sameSite: "lax" as const,
  secure: SITE_URL.startsWith("https://"),
  path: "/",
};

/** Cookies to set after sign-in or refresh: [name, value, options]. */
export function tokenCookies(tokens: Tokens) {
  const refreshAge = tokens.refresh_expires_in || 30 * 60;
  return [
    [ACCESS_COOKIE, tokens.access_token, { ...cookieBase, maxAge: refreshAge }],
    [REFRESH_COOKIE, tokens.refresh_token, { ...cookieBase, maxAge: refreshAge }],
  ] as const;
}

export const loginCookieOptions = { ...cookieBase, maxAge: 10 * 60 };

/** Random URL-safe string (state, PKCE verifier). */
export function randomToken(bytes = 32): string {
  return Buffer.from(crypto.getRandomValues(new Uint8Array(bytes))).toString("base64url");
}

/** PKCE S256 challenge of a verifier. */
export async function pkceChallenge(verifier: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return Buffer.from(digest).toString("base64url");
}

/** A path on this site only (no open redirect to another host). */
export function safeReturnPath(value: string | null | undefined): string | null {
  return value && value.startsWith("/") && !value.startsWith("//") && !value.startsWith("/\\") ? value : null;
}
