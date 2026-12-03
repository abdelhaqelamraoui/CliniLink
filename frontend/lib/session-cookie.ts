/**
 * The demo session cookie. Pure module: read by proxy.ts and by lib/session.ts.
 *
 * TODO(auth): replace with Keycloak. Sign-in redirects to the realm "clinilink", client
 * "clinilink-web" (public, PKCE S256, redirect http://localhost:3000/*); a route handler exchanges
 * the code and stores the tokens in an httpOnly cookie. The role then comes from the access
 * token's realm_access.roles, verified against the realm's JWKS, never from a readable cookie.
 */
import type { Role } from "./api/types";

export const SESSION_COOKIE = "clinilink_session";

export interface SessionClaims {
  sub: string;
  role: Role;
}

const ROLES: readonly Role[] = ["PATIENT", "DOCTOR", "STAFF", "ADMIN", "SUPER_ADMIN"];

export function encodeSession(claims: SessionClaims): string {
  return encodeURIComponent(JSON.stringify(claims));
}

export function decodeSession(value: string | undefined): SessionClaims | null {
  if (!value) return null;
  try {
    const data = JSON.parse(decodeURIComponent(value)) as Partial<SessionClaims>;
    return typeof data.sub === "string" && ROLES.includes(data.role as Role) ? { sub: data.sub, role: data.role as Role } : null;
  } catch {
    return null;
  }
}
