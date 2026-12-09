import Link from "next/link";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { ArrowIcon, CalendarIcon, CheckIcon, LanguagesIcon, ShieldIcon, StethoscopeIcon } from "../icons";
import { QueueCard } from "./queue-card";

const highlightIcons = [StethoscopeIcon, CalendarIcon, ShieldIcon, LanguagesIcon];

export function Hero({ locale, t, card }: { locale: Locale; t: Dictionary["hero"]; card: Dictionary["queueCard"] }) {
  return (
    <section className="relative isolate overflow-hidden">
      {/* Soft teal glow and a faint dot grid behind the hero. */}
      <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(60rem_32rem_at_85%_-10%,color-mix(in_srgb,var(--primary)_16%,transparent),transparent_70%),radial-gradient(40rem_24rem_at_0%_10%,color-mix(in_srgb,var(--brand-mint)_14%,transparent),transparent_70%)]" />
      <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(var(--border-strong)_1px,transparent_1px)] bg-size-[22px_22px] opacity-50 [mask-image:linear-gradient(to_bottom,black,transparent_85%)]" />

      <div className="mx-auto grid max-w-6xl items-center gap-16 px-4 pt-16 pb-20 sm:px-6 sm:pt-24 lg:grid-cols-[1.05fr_1fr] lg:gap-14 lg:pb-28">
        <div className="animate-rise text-center lg:text-start">
          <p className="inline-flex items-center gap-2 rounded-full border border-[color-mix(in_srgb,var(--primary)_22%,transparent)] bg-card/80 py-1 ps-1 pe-3.5 text-xs font-medium text-fg-2 shadow-xs backdrop-blur">
            <span className="rounded-full bg-primary px-2 py-0.5 text-2xs font-semibold text-primary-foreground">CliniLink</span>
            {t.badge}
          </p>
          <h1 className="mt-7 text-4xl font-bold tracking-[-0.04em] text-balance text-navy sm:text-5xl lg:text-[3.6rem] lg:leading-[1.05]">
            {t.titleStart}{" "}
            <span className="bg-linear-to-r from-primary to-[#16a39a] bg-clip-text text-transparent rtl:bg-linear-to-l">{t.titleHighlight}</span>
          </h1>
          <p className="mx-auto mt-6 max-w-xl text-lg leading-relaxed text-fg-2 lg:mx-0">{t.subtitle}</p>

          <div className="mt-10 flex flex-col items-center gap-3 sm:flex-row sm:justify-center lg:justify-start">
            <Button asChild size="lg" className="group w-full shadow-[0_8px_20px_-8px_color-mix(in_srgb,var(--primary)_70%,transparent)] sm:w-auto">
              <Link href={`/${locale}/patient/doctors`}>
                {t.primaryCta}
                <ArrowIcon className="transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5" />
              </Link>
            </Button>
            <Button asChild size="lg" variant="outline" className="w-full sm:w-auto">
              <a href="#for-doctors"><StethoscopeIcon />{t.secondaryCta}</a>
            </Button>
          </div>

          <ul className="mt-9 flex flex-wrap justify-center gap-x-6 gap-y-2.5 text-ui text-fg-2 lg:justify-start">
            {t.points.map((p) => (
              <li key={p} className="flex items-center gap-2">
                <span className="grid size-5 place-items-center rounded-full bg-[color-mix(in_srgb,var(--green)_13%,transparent)] text-success">
                  <CheckIcon className="size-3" strokeWidth={2.6} />
                </span>
                {p}
              </li>
            ))}
          </ul>
        </div>

        <QueueCard t={card} />
      </div>

      {/* Highlights strip */}
      <div className="mx-auto max-w-6xl px-4 pb-16 sm:px-6">
        <ul className="grid gap-px overflow-hidden rounded-xl border bg-border shadow-card sm:grid-cols-2 lg:grid-cols-4">
          {t.highlights.map((h, i) => {
            const Icon = highlightIcons[i % highlightIcons.length];
            return (
              <li key={h.title} className="flex items-start gap-3.5 bg-card p-5">
                <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] text-primary">
                  <Icon className="size-5" />
                </span>
                <div>
                  <p className="font-semibold text-navy">{h.title}</p>
                  <p className="mt-0.5 text-ui leading-snug text-fg-3">{h.text}</p>
                </div>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
