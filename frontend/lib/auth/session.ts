/**
 * The signed-in user, read on the server from the httpOnly token cookie (Server Components).
 * proxy.ts has already refreshed an expiring token before the page renders.
 */
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { getLocale } from "@/i18n/get-dictionary";
import { getMyProfile } from "../api/users";
import { areaForRole, areaHome, clientSession, type Area, type Session } from "../session";
import { ACCESS_COOKIE, isFresh, readClaims, userFromClaims } from "./tokens";

/** Current session, or null when nobody is signed in (or the token expired). */
export async function readSession(): Promise<Session | null> {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!isFresh(token)) return null;
  const claims = readClaims(token);
  const user = claims && userFromClaims(claims);
  return user ? { user, accessToken: token } : null;
}

/**
 * Session of a page in `area`. Sends visitors who are not signed in to the sign-in page, and
 * signed-in users of another area to their own home.
 */
export async function getSession(area: Area): Promise<Session> {
  const [locale, session] = await Promise.all([getLocale(), readSession()]);
  if (!session) {
    redirect(`/${locale}/sign-in?returnTo=${encodeURIComponent(`/${locale}${areaHome[area]}`)}`);
  }
  const home = areaHome[areaForRole(session.user.role)];
  if (home !== areaHome[area]) redirect(`/${locale}${home}`);
  return session;
}

/**
 * The session for the app shell, without its token (it goes to Client Components). The name comes
 * from the user's profile in user-auth-service, which the user can edit: the token only carries
 * the name given at sign-up. Falls back to the token's name if the service cannot be reached.
 */
export async function shellSession(session: Session): Promise<Session> {
  const shown = clientSession(session);
  try {
    const profile = await getMyProfile(session);
    return { user: { ...shown.user, firstName: profile.firstName, lastName: profile.lastName, phone: profile.phone ?? undefined } };
  } catch {
    return shown;
  }
}
