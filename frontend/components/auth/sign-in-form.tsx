import Link from "next/link";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { ArrowIcon, LockIcon } from "../icons";
import { Notice } from "../common/notice";

export type SignInError = keyof Dictionary["auth"]["signInErrors"];

/**
 * Sign-in goes through Keycloak: the button starts the OpenID Connect flow (/api/auth/login),
 * Keycloak shows its own login page, then sends the user back signed in.
 */
export function SignInForm({ locale, t, returnTo, error }: { locale: Locale; t: Dictionary["auth"]; returnTo?: string; error?: SignInError }) {
  const login = `/api/auth/login${returnTo ? `?returnTo=${encodeURIComponent(returnTo)}` : ""}`;
  return (
    <div className="flex flex-col gap-5">
      {error && <Notice tone="destructive">{t.signInErrors[error]}</Notice>}
      {/* A plain link: /api/auth/login is a redirect, not a page Next.js should prefetch. */}
      <Button asChild size="lg" className="group w-full">
        <a href={login}>
          {t.signIn}
          <ArrowIcon className="transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5" />
        </a>
      </Button>
      <p className="flex items-center justify-center gap-2 text-xs text-fg-3">
        <LockIcon className="size-3.5" />
        {t.keycloakNote}
      </p>
      <p className="border-t pt-5 text-center text-ui text-fg-2">
        {t.noAccount} <Link href={`/${locale}/sign-up`} className="font-semibold text-primary hover:underline">{t.createAccount}</Link>
      </p>
    </div>
  );
}
