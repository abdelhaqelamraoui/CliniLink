import { NextResponse, type NextRequest } from "next/server";
import { defaultLocale, hasLocale, LOCALE_COOKIE, locales, type Locale } from "@/i18n/config";
import { ACCESS_COOKIE, REFRESH_COOKIE, isFresh, refreshTokens, tokenCookies, type Tokens } from "@/lib/auth/tokens";

/** Picks the visitor's language: saved choice, then browser languages, then English. */
function preferredLocale(request: NextRequest): Locale {
  const saved = request.cookies.get(LOCALE_COOKIE)?.value;
  if (saved && hasLocale(saved)) return saved;

  const ranked = (request.headers.get("accept-language") ?? "")
    .split(",")
    .map((part) => {
      const [tag, q] = part.trim().split(";q=");
      return { lang: tag.toLowerCase().split("-")[0], q: q ? Number(q) : 1 };
    })
    .sort((a, b) => b.q - a.q);
  return ranked.find((r) => hasLocale(r.lang))?.lang as Locale | undefined ?? defaultLocale;
}

/**
 * Keeps the session alive: when the access token is about to expire, gets a new one with the
 * refresh token, so the page renders with a valid token. null = nothing to change; "signed-out"
 * = the refresh token is no longer valid (the cookies are cleared).
 */
async function refreshSession(request: NextRequest): Promise<Tokens | "signed-out" | null> {
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (!refresh || isFresh(request.cookies.get(ACCESS_COOKIE)?.value)) return null;
  return (await refreshTokens(refresh)) ?? "signed-out";
}

export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const current = locales.find((l) => pathname === `/${l}` || pathname.startsWith(`/${l}/`));

  if (!current) {
    request.nextUrl.pathname = `/${preferredLocale(request)}${pathname === "/" ? "" : pathname}`;
    return NextResponse.redirect(request.nextUrl);
  }

  // The page reads the token from the request cookies: hand it the refreshed ones.
  const refreshed = await refreshSession(request);
  if (refreshed === "signed-out") {
    request.cookies.delete(ACCESS_COOKIE);
    request.cookies.delete(REFRESH_COOKIE);
  } else if (refreshed) {
    for (const [name, value] of tokenCookies(refreshed)) request.cookies.set(name, value);
  }
  const response = NextResponse.next({ request: { headers: request.headers } });

  if (refreshed === "signed-out") {
    response.cookies.delete(ACCESS_COOKIE);
    response.cookies.delete(REFRESH_COOKIE);
  } else if (refreshed) {
    for (const [name, value, options] of tokenCookies(refreshed)) response.cookies.set(name, value, options);
  }
  // Remember the language in use, so "/" sends the visitor back to it next time.
  if (request.cookies.get(LOCALE_COOKIE)?.value !== current) {
    response.cookies.set(LOCALE_COOKIE, current, { path: "/", maxAge: 60 * 60 * 24 * 365, sameSite: "lax" });
  }
  return response;
}

export const config = {
  // Everything except Next internals, API routes and files with an extension (icons, images...).
  matcher: ["/((?!_next|api|.*\\..*).*)"],
};
