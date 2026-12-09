/**
 * POST /api/auth/logout  (forms in the app shell and the profile window)
 * Ends the Keycloak session through the gateway (user-auth-service), clears the token cookies
 * and goes back to the sign-in page. With the form field all_sessions=true it ends every session
 * of the user (all their browsers and devices), not just this one.
 */
import { NextResponse, type NextRequest } from "next/server";
import { apiFetch } from "@/lib/api/client";
import { ACCESS_COOKIE, REFRESH_COOKIE, SITE_URL } from "@/lib/auth/tokens";
import { defaultLocale, hasLocale, LOCALE_COOKIE } from "@/i18n/config";

export async function POST(request: NextRequest) {
  // Only forms of this site may sign the user out.
  const origin = request.headers.get("origin");
  if (origin && origin !== new URL(SITE_URL).origin) return new NextResponse(null, { status: 403 });

  const access = request.cookies.get(ACCESS_COOKIE)?.value;
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  const form = await request.formData().catch(() => null);
  const everywhere = form?.get("all_sessions") === "true";
  if (access && (refresh || everywhere)) {
    // Best effort: the cookies are cleared even if the gateway cannot be reached.
    const body = everywhere ? { all_sessions: true } : { refresh_token: refresh };
    await apiFetch("/auth/logout", { method: "POST", token: access, body }).catch(() => undefined);
  }

  const saved = request.cookies.get(LOCALE_COOKIE)?.value ?? "";
  const locale = hasLocale(saved) ? saved : defaultLocale;
  // 303: the browser follows with a GET.
  const response = NextResponse.redirect(new URL(`/${locale}/sign-in`, SITE_URL), 303);
  response.cookies.delete(ACCESS_COOKIE);
  response.cookies.delete(REFRESH_COOKIE);
  return response;
}
