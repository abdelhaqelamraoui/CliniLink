import { NextResponse, type NextRequest } from "next/server";
import { defaultLocale, hasLocale, LOCALE_COOKIE, locales, type Locale } from "@/i18n/config";
import { rolesFor } from "@/lib/access";
import { SESSION_COOKIE, decodeSession } from "@/lib/session-cookie";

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
 * Patient, doctor and back-office pages need a signed-in user with the right role (lib/access.ts).
 * Signed out: to sign-in, then back. Wrong role: the 403 page, at the same URL.
 * The pages check again (requireSession), and the services check every API call.
 */
function guard(request: NextRequest, locale: Locale): NextResponse | null {
  const path = request.nextUrl.pathname.slice(locale.length + 1) || "/";
  const roles = rolesFor(path);
  if (!roles) return null;

  const session = decodeSession(request.cookies.get(SESSION_COOKIE)?.value);
  if (!session) {
    const signIn = new URL(`/${locale}/sign-in`, request.url);
    signIn.searchParams.set("next", request.nextUrl.pathname + request.nextUrl.search);
    return NextResponse.redirect(signIn);
  }
  if (!roles.includes(session.role)) {
    return NextResponse.rewrite(new URL(`/${locale}/forbidden`, request.url), { status: 403 });
  }
  return null;
}

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const current = locales.find((l) => pathname === `/${l}` || pathname.startsWith(`/${l}/`));

  if (current) {
    const response = guard(request, current) ?? NextResponse.next();
    // Remember the language in use, so "/" sends the visitor back to it next time.
    if (request.cookies.get(LOCALE_COOKIE)?.value !== current) {
      response.cookies.set(LOCALE_COOKIE, current, { path: "/", maxAge: 60 * 60 * 24 * 365, sameSite: "lax" });
    }
    return response;
  }

  request.nextUrl.pathname = `/${preferredLocale(request)}${pathname === "/" ? "" : pathname}`;
  return NextResponse.redirect(request.nextUrl);
}

export const config = {
  // Everything except Next internals, API routes and files with an extension (icons, images...).
  matcher: ["/((?!_next|api|.*\\..*).*)"],
};
