/**
 * GET /api/auth/login[?returnTo=/en/patient][&register=1]
 * Starts sign-in (or sign-up): asks the gateway (user-auth-service) for Keycloak's login or
 * registration URL, with PKCE, and sends the browser there. Keycloak returns to /api/auth/callback.
 */
import { NextResponse, type NextRequest } from "next/server";
import { apiFetch } from "@/lib/api/client";
import { defaultLocale, hasLocale, LOCALE_COOKIE } from "@/i18n/config";
import {
  CALLBACK_URL, LOGIN_COOKIE, SITE_URL, loginCookieOptions, pkceChallenge, randomToken, safeReturnPath,
} from "@/lib/auth/tokens";

export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const saved = request.cookies.get(LOCALE_COOKIE)?.value ?? "";
  const locale = hasLocale(saved) ? saved : defaultLocale;
  const returnTo = safeReturnPath(params.get("returnTo"));
  const state = randomToken();
  const verifier = randomToken(48);

  const query = new URLSearchParams({
    redirect_uri: CALLBACK_URL,
    state,
    code_challenge: await pkceChallenge(verifier),
    code_challenge_method: "S256",
    ui_locales: locale,
    format: "json",
  });
  const endpoint = params.get("register") === "1" ? "/auth/register" : "/auth/login";
  try {
    const { authorization_url } = await apiFetch<{ authorization_url: string }>(`${endpoint}?${query}`);
    const response = NextResponse.redirect(authorization_url);
    response.cookies.set(LOGIN_COOKIE, JSON.stringify({ state, verifier, returnTo }), loginCookieOptions);
    return response;
  } catch {
    // Gateway or user-auth-service down: back to the sign-in page with an error.
    return NextResponse.redirect(new URL(`/${locale}/sign-in?error=unavailable`, SITE_URL));
  }
}
