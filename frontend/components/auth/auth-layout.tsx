import Link from "next/link";
import type { ReactNode } from "react";
import type { Locale } from "@/i18n/config";
import { LanguageSwitcher } from "../language-switcher";
import { Logo } from "../logo";

export function AuthLayout({ locale, languageLabel, title, subtitle, children, aside }: {
  locale: Locale;
  languageLabel: string;
  title: string;
  subtitle: string;
  children: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <div className="min-h-dvh bg-gradient-to-br from-teal-50 via-white to-sky-50">
      <header className="mx-auto flex h-16 max-w-6xl items-center px-4 sm:px-6">
        <Link href={`/${locale}`} aria-label="CliniLink"><Logo id="auth" /></Link>
        <div className="ms-auto"><LanguageSwitcher current={locale} label={languageLabel} /></div>
      </header>
      <main className="mx-auto grid max-w-5xl gap-8 px-4 py-10 sm:px-6 lg:grid-cols-2 lg:py-16">
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xl shadow-slate-900/5 sm:p-8">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
          <p className="mt-1 text-slate-600">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>
        {aside}
      </main>
    </div>
  );
}
