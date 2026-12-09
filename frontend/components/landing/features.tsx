import type { Dictionary } from "@/i18n/dictionaries/en";
import { BellIcon, CalendarIcon, QueueIcon, ReportIcon, SearchIcon, StarIcon } from "../icons";
import { SectionHeading } from "./section-heading";

const icons = [SearchIcon, CalendarIcon, QueueIcon, BellIcon, ReportIcon, StarIcon];

export function Features({ t }: { t: Dictionary["features"] }) {
  return (
    <section id="features" className="border-y bg-card py-24 sm:py-28">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <SectionHeading eyebrow={t.eyebrow} title={t.title} subtitle={t.subtitle} />
        <ul className="mt-16 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {t.items.map((item, i) => {
            const Icon = icons[i % icons.length];
            return (
              <li key={item.title} className="group relative rounded-xl border bg-background p-6 transition-[box-shadow,transform,border-color] duration-200 hover:-translate-y-0.5 hover:border-[color-mix(in_srgb,var(--primary)_30%,var(--border))] hover:shadow-pop">
                <span className="grid size-12 place-items-center rounded-xl bg-linear-to-br from-primary to-[#16a39a] text-white shadow-[0_6px_16px_-6px_color-mix(in_srgb,var(--primary)_80%,transparent)]">
                  <Icon className="size-[22px]" />
                </span>
                <h3 className="mt-5 text-lg font-semibold text-navy">{item.title}</h3>
                <p className="mt-2 leading-relaxed text-fg-2">{item.description}</p>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
