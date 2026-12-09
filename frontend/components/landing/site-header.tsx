import Link from "next/link";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { Logo } from "../logo";
import { LanguageSwitcher } from "../language-switcher";

export function SiteHeader({ locale, t }: { locale: Locale; t: Dictionary["nav"] }) {
  const links = [
    { href: "#features", label: t.features },
    { href: "#how-it-works", label: t.howItWorks },
    { href: "#for-doctors", label: t.forDoctors },
  ];
  return (
    <header className="sticky top-0 z-30 border-b border-border/70 bg-[color-mix(in_srgb,var(--card)_82%,transparent)] backdrop-blur-lg">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-8 px-4 sm:px-6">
        <Link href={`/${locale}`} aria-label="CliniLink" className="rounded-md focus-visible:ring-[3px] focus-visible:ring-ring/30 focus-visible:outline-none">
          <Logo id="header" size="sm" />
        </Link>
        <nav aria-label={t.menu} className="hidden md:block">
          <ul className="flex items-center gap-1">
            {links.map((l) => (
              <li key={l.href}>
                <a href={l.href} className="rounded-md px-3 py-2 text-ui font-medium text-fg-2 transition-colors hover:bg-surface-2 hover:text-foreground">
                  {l.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="ms-auto flex items-center gap-2">
          <LanguageSwitcher current={locale} label={t.language} />
          <Button asChild variant="ghost" className="max-sm:hidden"><Link href={`/${locale}/sign-in`}>{t.signIn}</Link></Button>
          <Button asChild><Link href={`/${locale}/sign-up`}>{t.getStarted}</Link></Button>
        </div>
      </div>
    </header>
  );
}
