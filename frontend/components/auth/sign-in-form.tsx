"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { signIn } from "@/lib/api/auth";
import { errorMessage } from "@/lib/errors";
import { areaForRole, areaHome } from "@/lib/session";
import { Button, Field, Input, Notice } from "../ui";

export function SignInForm({ locale, t, errors }: { locale: Locale; t: Dictionary["auth"]; errors: Dictionary["common"]["errors"] }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await signIn(email, password);
      router.push(`/${locale}${areaHome[areaForRole(user.role)]}`);
    } catch (err) {
      setError(errorMessage(err, errors));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <Field label={t.email}><Input type="email" required autoComplete="email" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
      <Field label={t.password}><Input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
      <div className="text-end"><a href="#" className="text-sm font-medium text-teal-700 hover:text-teal-900">{t.forgot}</a></div>
      {error && <Notice tone="rose">{error}</Notice>}
      <Button type="submit" size="lg" className="w-full" disabled={busy}>{busy ? t.signingIn : t.signIn}</Button>
      <p className="text-center text-sm text-slate-600">
        {t.noAccount} <Link href={`/${locale}/sign-up`} className="font-semibold text-teal-700 hover:text-teal-900">{t.createAccount}</Link>
      </p>
      <p className="text-center text-xs text-slate-400">{t.keycloakNote}</p>
    </form>
  );
}
