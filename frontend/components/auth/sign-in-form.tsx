import Link from "next/link";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { buttonClass, Notice } from "../ui";

export type SignInError = keyof Dictionary["auth"]["signInErrors"];

/**
 * Sign-in goes through Keycloak: the button starts the OpenID Connect flow (/api/auth/login),
 * Keycloak shows its own login page, then sends the user back signed in.
 */
export function SignInForm({ locale, t, returnTo, error }: { locale: Locale; t: Dictionary["auth"]; returnTo?: string; error?: SignInError }) {
  const login = `/api/auth/login${returnTo ? `?returnTo=${encodeURIComponent(returnTo)}` : ""}`;
  return (
    <div className="space-y-4">
      {error && <Notice tone="rose">{t.signInErrors[error]}</Notice>}
      {/* A plain link: /api/auth/login is a redirect, not a page Next.js should prefetch. */}
      <a href={login} className={buttonClass({ size: "lg" }, "w-full")}>{t.signIn}</a>
      <p className="text-center text-sm text-slate-600">
        {t.noAccount} <Link href={`/${locale}/sign-up`} className="font-semibold text-teal-700 hover:text-teal-900">{t.createAccount}</Link>
      </p>
      <p className="text-center text-xs text-slate-400">{t.keycloakNote}</p>
    </div>
  );
}
