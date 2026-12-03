"use client";

import Link from "next/link";
import { useActionState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { signInAction, type SignInState } from "@/lib/auth-actions";
import { Button, Field, Input, Notice } from "../ui";

export function SignInForm({ locale, next, t, errors }: {
  locale: Locale;
  next: string;
  t: Dictionary["auth"];
  errors: Dictionary["common"]["errors"];
}) {
  const [state, action, pending] = useActionState<SignInState, FormData>(signInAction, { error: null });
  const error = state.error ? (errors[state.error as keyof typeof errors] ?? errors.generic) : null;

  return (
    <form action={action} className="space-y-4">
      <input type="hidden" name="lang" value={locale} />
      <input type="hidden" name="next" value={next} />
      <Field label={t.email}><Input name="email" type="email" required autoComplete="email" dir="ltr" /></Field>
      <Field label={t.password}><Input name="password" type="password" required autoComplete="current-password" /></Field>
      {/* TODO(auth): Keycloak's reset-password flow. */}
      <div className="text-end"><span className="text-sm font-medium text-slate-400">{t.forgot}</span></div>
      {error && <Notice tone="rose">{error}</Notice>}
      <Button type="submit" size="lg" className="w-full" disabled={pending}>{pending ? t.signingIn : t.signIn}</Button>
      <p className="text-center text-sm text-slate-600">
        {t.noAccount} <Link href={`/${locale}/sign-up`} className="font-semibold text-teal-700 hover:text-teal-900">{t.createAccount}</Link>
      </p>
      <p className="text-center text-xs text-slate-400">{t.keycloakNote}</p>
    </form>
  );
}
