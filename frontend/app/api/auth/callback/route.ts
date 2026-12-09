/**
 * GET /api/auth/callback?code=...&state=...  (Keycloak sends the browser here after sign-in)
 * Exchanges the code for tokens, stores them in httpOnly cookies, makes sure the user has a
 * profile in user-auth-service, and goes to the page asked for (or the user's home).
 */
import { NextResponse, type NextRequest } from "next/server";
import { ApiError, apiFetch } from "@/lib/api/client";
import {
  LOGIN_COOKIE, SITE_URL, exchangeCode, readClaims, safeReturnPath, tokenCookies, userFromClaims,
} from "@/lib/auth/tokens";
import { defaultLocale, hasLocale, LOCALE_COOKIE } from "@/i18n/config";
import { areaForRole, areaHome } from "@/lib/session";

export async function GET(request: NextRequest) {
  const saved = request.cookies.get(LOCALE_COOKIE)?.value ?? "";
  const locale = hasLocale(saved) ? saved : defaultLocale;
  const fail = (reason: string) => {
    const response = NextResponse.redirect(new URL(`/${locale}/sign-in?error=${reason}`, SITE_URL));
    response.cookies.delete(LOGIN_COOKIE);
    return response;
  };

  let pending: { state?: string; verifier?: string; returnTo?: string | null } = {};
  try {
    pending = JSON.parse(request.cookies.get(LOGIN_COOKIE)?.value ?? "{}");
  } catch {
    /* treated as missing below */
  }
  const params = request.nextUrl.searchParams;
  const code = params.get("code");
  if (params.get("error")) return fail("cancelled");
  if (!code || !pending.state || !pending.verifier || params.get("state") !== pending.state) return fail("expired");

  const tokens = await exchangeCode(code, pending.verifier);
  const claims = tokens && readClaims(tokens.access_token);
  const user = claims && userFromClaims(claims);
  if (!tokens || !user) return fail("failed");

  // First sign-in of a self-registered patient: create the profile in user-auth-service.
  // Staff, doctors and admins are created by an administrator (or seed-dev) and already have one.
  try {
    await apiFetch("/users/me", { token: tokens.access_token });
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      await apiFetch("/users/me", { method: "POST", token: tokens.access_token }).catch(() => undefined);
    }
  }

  const target = safeReturnPath(pending.returnTo) ?? `/${locale}${areaHome[areaForRole(user.role)]}`;
  const response = NextResponse.redirect(new URL(target, SITE_URL));
  for (const [name, value, options] of tokenCookies(tokens)) response.cookies.set(name, value, options);
  response.cookies.delete(LOGIN_COOKIE);
  return response;
}
