import Link from "next/link";
import type { ReactNode } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { CheckIcon } from "../icons";
import { LanguageSwitcher } from "../language-switcher";
import { Logo, LogoMark } from "../logo";

/**
 * Sign-in and sign-up: the form on one side, a brand panel on the other (wide screens only).
 * Keycloak's login theme (user-auth-service/keycloak/themes/clinilink) draws the same layout.
 */
export function AuthLayout({ locale, languageLabel, title, subtitle, panel, children, aside }: {
  locale: Locale;
  languageLabel: string;
  title: string;
  subtitle: string;
  panel: Dictionary["auth"]["panel"];
  children: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <div className="grid min-h-dvh flex-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <div className="flex flex-col bg-card">
        <header className="flex items-center justify-between px-6 py-5 sm:px-10">
          <Link href={`/${locale}`} aria-label="CliniLink" className="rounded-md focus-visible:ring-[3px] focus-visible:ring-ring/30 focus-visible:outline-none">
            <Logo id="auth" size="sm" />
          </Link>
          <LanguageSwitcher current={locale} label={languageLabel} variant="outline" />
        </header>
        <main className="flex flex-1 items-center justify-center px-6 pt-6 pb-16 sm:px-10">
          <div className="flex w-full max-w-[400px] animate-rise flex-col gap-6">
            <div>
              <h1 className="text-3xl font-bold tracking-[-0.03em] text-navy">{title}</h1>
              <p className="mt-2 text-base text-fg-2">{subtitle}</p>
            </div>
            {children}
            {aside}
          </div>
        </main>
      </div>

      <AuthPanel panel={panel} />
    </div>
  );
}

/** The brand side: navy-to-teal gradient, the promise of the platform, three points. */
function AuthPanel({ panel }: { panel: Dictionary["auth"]["panel"] }) {
  return (
    <aside className="relative isolate hidden overflow-hidden bg-linear-to-br from-navy via-[#0b4a63] to-primary text-white lg:flex lg:flex-col lg:justify-center lg:px-16 xl:px-20">
      <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(rgba(255,255,255,0.12)_1px,transparent_1px)] bg-size-[22px_22px] [mask-image:linear-gradient(to_bottom,black,transparent)]" />
      <LogoMark id="auth-panel" className="absolute -end-24 -bottom-24 -z-10 size-[26rem] rotate-12 opacity-[0.08]" />
      <div className="max-w-md">
        <LogoMark id="auth-panel-small" className="size-14 drop-shadow-lg" />
        <h2 className="mt-10 text-4xl font-bold tracking-[-0.03em] leading-tight">
          {panel.title} <span className="text-mint">{panel.highlight}</span>
        </h2>
        <p className="mt-5 text-lg leading-relaxed text-white/75">{panel.text}</p>
        <ul className="mt-10 space-y-4">
          {panel.points.map((p) => (
            <li key={p} className="flex items-center gap-3.5 text-base text-white/90">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-white/10 text-mint ring-1 ring-white/15">
                <CheckIcon className="size-4" strokeWidth={2.4} />
              </span>
              {p}
            </li>
          ))}
        </ul>
      </div>
    </aside>
  );
}
