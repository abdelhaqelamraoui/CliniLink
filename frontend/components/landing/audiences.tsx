import type { Dictionary } from "@/i18n/dictionaries/en";
import { cn } from "@/lib/utils";
import { BuildingIcon, CheckIcon, StethoscopeIcon, UserIcon } from "../icons";
import { SectionHeading } from "./section-heading";

const icons = [UserIcon, StethoscopeIcon, BuildingIcon];

/** Patients, doctors, staff: on the navy band, the middle card (doctors) stands out. */
export function Audiences({ t }: { t: Dictionary["audiences"] }) {
  return (
    <section id="for-doctors" className="relative isolate overflow-hidden bg-navy py-24 sm:py-28">
      <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(50rem_28rem_at_50%_0%,color-mix(in_srgb,var(--primary)_45%,transparent),transparent_70%)]" />
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <SectionHeading eyebrow={t.eyebrow} title={t.title} inverted />
        <div className="mt-16 grid gap-5 md:grid-cols-3">
          {t.items.map((group, i) => {
            const Icon = icons[i % icons.length];
            const featured = i === 1;
            return (
              <div key={group.title} className={cn(
                "rounded-2xl p-7",
                featured ? "bg-card text-foreground shadow-pop md:-my-3 md:py-10" : "border border-white/12 bg-white/[0.04] text-white",
              )}>
                <span className={cn("grid size-12 place-items-center rounded-xl", featured ? "bg-primary text-white" : "bg-white/10 text-mint")}>
                  <Icon className="size-[22px]" />
                </span>
                <h3 className={cn("mt-5 text-xl font-semibold", featured ? "text-navy" : "text-white")}>{group.title}</h3>
                <ul className="mt-5 space-y-3">
                  {group.points.map((p) => (
                    <li key={p} className={cn("flex gap-3", featured ? "text-fg-2" : "text-white/75")}>
                      <span className={cn("mt-0.5 grid size-5 shrink-0 place-items-center rounded-full", featured ? "bg-[color-mix(in_srgb,var(--primary)_12%,transparent)] text-primary" : "bg-white/10 text-mint")}>
                        <CheckIcon className="size-3" strokeWidth={2.6} />
                      </span>
                      {p}
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
