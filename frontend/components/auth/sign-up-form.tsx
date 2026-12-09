import Link from "next/link";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { buttonClass } from "../ui";

/**
 * Patients register on Keycloak's registration page (password rules, email verification), reached
 * through user-auth-service (/api/auth/login?register=1). Their CliniLink profile is created on
 * their first sign-in (see app/api/auth/callback).
 */
export function SignUpForm({ locale, t }: { locale: Locale; t: Dictionary["auth"] }) {
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">{t.signUpNote}</p>
      {/* A plain link, not <Link>: /api/auth/login is a redirect to Keycloak, not a page (no prefetch). */}
      {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
      <a href="/api/auth/login?register=1" className={buttonClass({ size: "lg" }, "w-full")}>{t.createAccount}</a>
      <p className="text-xs text-slate-500">{t.terms}</p>
      <p className="text-center text-sm text-slate-600">
        {t.haveAccount} <Link href={`/${locale}/sign-in`} className="font-semibold text-teal-700 hover:text-teal-900">{t.signIn}</Link>
      </p>
    </div>
  );
}
