import type { Dictionary } from "@/i18n/dictionaries/en";
import { CalendarIcon, ClockIcon, SearchIcon } from "../icons";
import { SectionHeading } from "./section-heading";

const icons = [SearchIcon, CalendarIcon, ClockIcon];

export function Steps({ t, locale }: { t: Dictionary["steps"]; locale: string }) {
  const number = new Intl.NumberFormat(locale, { minimumIntegerDigits: 2 });
  return (
    <section id="how-it-works" className="py-24 sm:py-28">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <SectionHeading eyebrow={t.eyebrow} title={t.title} />
        <ol className="relative mt-16 grid gap-6 md:grid-cols-3">
          <div aria-hidden="true" className="absolute inset-x-[17%] top-12 hidden border-t-2 border-dashed border-[color-mix(in_srgb,var(--primary)_30%,transparent)] md:block" />
          {t.items.map((step, i) => {
            const Icon = icons[i % icons.length];
            return (
              <li key={step.title} className="relative flex flex-col items-center text-center">
                <span className="relative grid size-24 place-items-center rounded-full border bg-card shadow-card">
                  <span className="grid size-16 place-items-center rounded-full bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] text-primary">
                    <Icon className="size-7" />
                  </span>
                  <span className="absolute -top-1 -end-1 grid size-8 place-items-center rounded-full bg-navy text-xs font-bold text-white tabular-nums ring-4 ring-background">
                    {number.format(i + 1)}
                  </span>
                </span>
                <h3 className="mt-6 text-lg font-semibold text-navy">{step.title}</h3>
                <p className="mt-2 max-w-xs leading-relaxed text-fg-2">{step.description}</p>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
