/**
 * Who is signed in, for Server Components and Server Functions only (uses next/headers).
 * Client Components import types and helpers from lib/user.ts instead.
 * The session is the demo cookie from lib/session-cookie.ts (TODO(auth): Keycloak tokens).
 */
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { getLocale } from "@/i18n/get-dictionary";
import { canOpen } from "./access";
import { findUser } from "./api/mock-data";
import { SESSION_COOKIE, decodeSession } from "./session-cookie";
import type { Session } from "./user";

export type { Session } from "./user";
export { fullName, isManager } from "./user";

export async function getSession(): Promise<Session | null> {
  const claims = decodeSession((await cookies()).get(SESSION_COOKIE)?.value);
  // TODO(api): the profile comes from the user-auth-service (GET /users/me), not from demo data.
  const user = claims ? findUser(claims.sub) : undefined;
  return user && user.role === claims!.role ? { user, accessToken: "demo-token" } : null;
}

/**
 * The session of a user allowed on `path` (without the language, e.g. "/admin/users").
 * Signed out: redirect to sign-in, then back here. Wrong role: the 403 page.
 * proxy.ts applies the same rules before rendering; this is the second check.
 */
export async function requireSession(path: string): Promise<Session> {
  const [session, locale] = await Promise.all([getSession(), getLocale()]);
  if (!session) redirect(`/${locale}/sign-in?next=${encodeURIComponent(`/${locale}${path}`)}`);
  if (!canOpen(session.user.role, path)) redirect(`/${locale}/forbidden`);
  return session;
}

