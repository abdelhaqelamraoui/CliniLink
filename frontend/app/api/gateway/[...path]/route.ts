/**
 * /api/gateway/<path>  ->  API gateway /api/v1/<path>
 *
 * Calls made from the browser (Client Components) come here: this route adds the access token
 * kept in the httpOnly cookie (refreshing it when it is about to expire) and forwards the call to
 * the gateway. The browser never sees the token, and the gateway stays the only way in.
 */
import { NextResponse, type NextRequest } from "next/server";
import { API_GATEWAY_URL } from "@/lib/api/client";
import { ACCESS_COOKIE, REFRESH_COOKIE, SITE_URL, isFresh, refreshTokens, tokenCookies, type Tokens } from "@/lib/auth/tokens";

/** Request headers passed on to the gateway (everything else is dropped). */
const FORWARDED = ["accept", "content-type", "idempotency-key", "x-correlation-id", "if-match", "accept-language"];

async function forward(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  // State-changing calls only from this site's own pages (the cookie is SameSite=Lax as well).
  const origin = request.headers.get("origin");
  if (request.method !== "GET" && origin && origin !== new URL(SITE_URL).origin) {
    return NextResponse.json({ status: 403, code: "FORBIDDEN", title: "Forbidden" }, { status: 403 });
  }

  let token = request.cookies.get(ACCESS_COOKIE)?.value;
  let refreshed: Tokens | null = null;
  if (!isFresh(token)) {
    const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
    refreshed = refresh ? await refreshTokens(refresh) : null;
    token = refreshed?.access_token;
  }

  const headers = new Headers();
  for (const name of FORWARDED) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  if (token) headers.set("authorization", `Bearer ${token}`);

  const path = (await params).path.map(encodeURIComponent).join("/");
  const body = request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer();
  let upstream: Response;
  try {
    upstream = await fetch(`${API_GATEWAY_URL}/${path}${request.nextUrl.search}`, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch {
    return NextResponse.json(
      { type: "about:blank", title: "Bad Gateway", status: 502, code: "BAD_GATEWAY", detail: "The API gateway cannot be reached." },
      { status: 502, headers: { "content-type": "application/problem+json" } },
    );
  }

  const responseHeaders = new Headers();
  for (const name of ["content-type", "x-correlation-id", "retry-after", "etag"]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  const response = new NextResponse(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers: responseHeaders });
  if (refreshed) {
    for (const [name, value, options] of tokenCookies(refreshed)) response.cookies.set(name, value, options);
  }
  return response;
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH, forward as DELETE };
