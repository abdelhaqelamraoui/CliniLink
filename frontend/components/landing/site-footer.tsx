import type { Dictionary } from "@/i18n/dictionaries/en";
import { Logo } from "../logo";

export function SiteFooter({ t, nav }: { t: Dictionary["footer"]; nav: Dictionary["nav"] }) {
  const year = new Date().getFullYear();
  const columns = [
    { title: t.product, links: [{ href: "#features", label: nav.features }, { href: "#how-it-works", label: nav.howItWorks }, { href: "#for-doctors", label: nav.forDoctors }] },
    { title: t.company, links: [{ href: "#", label: t.about }, { href: "#", label: t.contact }, { href: "#", label: t.privacy }] },
  ];
  return (
    <footer className="border-t bg-card">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-16 sm:px-6 md:grid-cols-[2fr_1fr_1fr]">
        <div>
          <Logo id="footer" size="sm" />
          <p className="mt-4 max-w-sm leading-relaxed text-fg-2">{t.tagline}</p>
        </div>
        {columns.map((col) => (
          <nav key={col.title} aria-label={col.title}>
            <h2 className="text-xs font-semibold tracking-[0.06em] text-navy uppercase">{col.title}</h2>
            <ul className="mt-4 space-y-3">
              {col.links.map((l) => (
                <li key={l.label}>
                  <a href={l.href} className="text-fg-2 transition-colors hover:text-primary">{l.label}</a>
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>
      <div className="border-t">
        <p className="mx-auto max-w-6xl px-4 py-6 text-xs text-fg-3 sm:px-6">
          © <span dir="ltr">{year}</span> CliniLink. {t.rights}
        </p>
      </div>
    </footer>
  );
}
