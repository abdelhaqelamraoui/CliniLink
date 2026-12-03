"use server";

/** Sign-in and sign-out (Server Functions). TODO(auth): redirect to Keycloak instead, see lib/session-cookie.ts. */
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { hasLocale } from "@/i18n/config";
import { canOpen, homeFor, safeNext } from "./access";
import { signIn } from "./api/auth";
import { users } from "./api/mock-data";
import type { User } from "./api/types";
import { errorCode } from "./errors";
import { SESSION_COOKIE, encodeSession } from "./session-cookie";

export interface SignInState {
  error: string | null;
}

const field = (form: FormData, name: string) => String(form.get(name) ?? "");
const langOf = (form: FormData) => {
  const lang = field(form, "lang");
  return hasLocale(lang) ? lang : "en";
};

async function startSession(user: User, lang: string, next: string | null): Promise<never> {
  (await cookies()).set(SESSION_COOKIE, encodeSession({ sub: user.id, role: user.role }), {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 8,
    // TODO(auth): secure: true behind HTTPS. Left off so the demo works on plain http://localhost.
  });
  // Back to the page that asked for sign-in, if this role may open it; otherwise the role's home.
  const target = safeNext(next);
  const rest = target?.replace(/^\/[a-z]{2}(?=\/|$)/, "") ?? "";
  redirect(target && canOpen(user.role, rest || "/") ? target : `/${lang}${homeFor(user.role)}`);
}

export async function signInAction(_prev: SignInState, form: FormData): Promise<SignInState> {
  let user: User;
  try {
    user = await signIn(field(form, "email"), field(form, "password"));
  } catch (e) {
    return { error: errorCode(e) };
  }
  return startSession(user, langOf(form), field(form, "next"));
}

/** Demo only: open the app as one of the sample accounts, without a password. */
export async function demoSignInAction(form: FormData): Promise<void> {
  const user = Object.values(users).find((u) => u.id === field(form, "userId"));
  if (!user) redirect(`/${langOf(form)}/sign-in`);
  await startSession(user, langOf(form), field(form, "next"));
}

export async function signOutAction(form: FormData): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
  redirect(`/${langOf(form)}/sign-in`);
}
