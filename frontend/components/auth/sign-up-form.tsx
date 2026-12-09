import Link from "next/link";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { ArrowIcon, LockIcon } from "../icons";

/**
 * Patients register on Keycloak's registration page (password rules, email verification), reached
 * through user-auth-service (/api/auth/login?register=1). Their CliniLink profile is created on
 * their first sign-in (see app/api/auth/callback).
 */
export function SignUpForm({ locale, t }: { locale: Locale; t: Dictionary["auth"] }) {
  return (
    <div className="flex flex-col gap-5">
      <p className="rounded-xl border bg-background px-4 py-3 text-ui leading-relaxed text-fg-2">{t.signUpNote}</p>
      {/* A plain link, not <Link>: /api/auth/login is a redirect to Keycloak, not a page (no prefetch). */}
      <Button asChild size="lg" className="group w-full">
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
        <a href="/api/auth/login?register=1">
          {t.createAccount}
          <ArrowIcon className="transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5" />
        </a>
      </Button>
      <p className="flex items-start justify-center gap-2 text-center text-xs text-fg-3">
        <LockIcon className="mt-0.5 size-3.5 shrink-0" />
        {t.terms}
      </p>
      <p className="border-t pt-5 text-center text-ui text-fg-2">
        {t.haveAccount} <Link href={`/${locale}/sign-in`} className="font-semibold text-primary hover:underline">{t.signIn}</Link>
      </p>
    </div>
  );
}
