"use client";

import Link from "next/link";
import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { signUp } from "@/lib/api/auth";
import { errorMessage } from "@/lib/errors";
import { Button, Field, Input, Notice } from "../ui";

export function SignUpForm({ locale, t, errors }: { locale: Locale; t: Dictionary["auth"]; errors: Dictionary["common"]["errors"] }) {
  const [form, setForm] = useState({ firstName: "", lastName: "", email: "", phone: "", password: "", confirm: "" });
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ tone: "emerald" | "rose"; text: string } | null>(null);
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (form.password !== form.confirm) {
      setStatus({ tone: "rose", text: t.passwordMismatch });
      return;
    }
    setBusy(true);
    setStatus(null);
    try {
      const { confirm: _confirm, ...input } = form;
      await signUp({ ...input, phone: input.phone || undefined });
      setStatus({ tone: "emerald", text: t.created });
    } catch (err) {
      setStatus({ tone: "rose", text: errorMessage(err, errors) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t.firstName}><Input required autoComplete="given-name" value={form.firstName} onChange={set("firstName")} /></Field>
        <Field label={t.lastName}><Input required autoComplete="family-name" value={form.lastName} onChange={set("lastName")} /></Field>
      </div>
      <Field label={t.email}><Input type="email" required autoComplete="email" dir="ltr" value={form.email} onChange={set("email")} /></Field>
      <Field label={t.phone}><Input type="tel" autoComplete="tel" dir="ltr" value={form.phone} onChange={set("phone")} /></Field>
      <Field label={t.password} hint={t.passwordHint}><Input type="password" required minLength={8} autoComplete="new-password" value={form.password} onChange={set("password")} /></Field>
      <Field label={t.confirmPassword}><Input type="password" required minLength={8} autoComplete="new-password" value={form.confirm} onChange={set("confirm")} /></Field>
      {status && <Notice tone={status.tone}>{status.text}{status.tone === "emerald" && <> <Link href={`/${locale}/sign-in`} className="font-semibold underline">{t.signIn}</Link></>}</Notice>}
      <Button type="submit" size="lg" className="w-full" disabled={busy}>{t.createAccount}</Button>
      <p className="text-xs text-slate-500">{t.terms}</p>
      <p className="text-center text-sm text-slate-600">
        {t.haveAccount} <Link href={`/${locale}/sign-in`} className="font-semibold text-teal-700 hover:text-teal-900">{t.signIn}</Link>
      </p>
    </form>
  );
}
