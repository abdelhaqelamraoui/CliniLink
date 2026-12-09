import { Card } from "@/components/ui/card";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { cn } from "@/lib/utils";
import { LiveBadge } from "../common/live-badge";
import { CalendarIcon, CheckIcon, StethoscopeIcon } from "../icons";

/** Illustration of the live queue a patient sees (mirrors the queue-resource-service data). */
export function QueueCard({ t }: { t: Dictionary["queueCard"] }) {
  const rows = [
    { n: 12, status: t.called, time: "09:45", tone: "called" },
    { n: 13, status: t.waiting, time: "10:00", tone: "waiting" },
    { n: 14, status: t.waiting, time: "10:15", tone: "waiting" },
    { n: 15, status: t.you, time: "10:30", tone: "you" },
  ] as const;

  return (
    <div className="relative mx-auto w-full max-w-md animate-rise [animation-delay:80ms]">
      <div aria-hidden="true" className="absolute -inset-4 -z-10 rounded-[28px] bg-linear-to-br from-[color-mix(in_srgb,var(--primary)_22%,transparent)] to-[color-mix(in_srgb,var(--brand-mint)_18%,transparent)] blur-2xl" />
      <Card className="overflow-hidden rounded-2xl shadow-pop">
        <div className="flex items-center gap-3 border-b px-5 py-4">
          <span className="grid size-10 place-items-center rounded-full bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] text-primary">
            <StethoscopeIcon className="size-5" />
          </span>
          <div className="min-w-0">
            <p className="truncate font-semibold text-navy">{t.doctorName}</p>
            <p className="text-xs text-fg-3">{t.doctorSpecialty}</p>
          </div>
          <span className="ms-auto"><LiveBadge label={t.live} /></span>
        </div>

        <div className="p-5 pb-12">
          <div className="grid grid-cols-3 overflow-hidden rounded-lg border text-center">
            <div className="px-2 py-3">
              <p className="text-xs text-fg-3">{t.nowServing}</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">#12</p>
            </div>
            <div className="border-x bg-[color-mix(in_srgb,var(--primary)_7%,transparent)] px-2 py-3">
              <p className="text-xs font-medium text-primary">{t.yourPosition}</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums text-primary">3</p>
            </div>
            <div className="px-2 py-3">
              <p className="text-xs text-fg-3">{t.estimatedTime}</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums" dir="ltr">10:30</p>
            </div>
          </div>
          <p className="mt-2 text-center text-xs font-medium text-primary">{t.ahead}</p>

          <ul className="mt-3 space-y-px">
            {rows.map((r) => (
              <li
                key={r.n}
                className={cn(
                  "flex h-11 items-center gap-3 rounded-lg px-3",
                  r.tone === "you" ? "bg-primary text-primary-foreground" : r.tone === "called" ? "bg-[color-mix(in_srgb,var(--blue)_10%,transparent)]" : "text-fg-2",
                )}
              >
                <span className={cn("w-9 font-semibold tabular-nums", r.tone === "you" ? "" : "text-foreground")}>#{r.n}</span>
                <span className="font-medium">{r.status}</span>
                <span className={cn("ms-auto tabular-nums", r.tone === "you" ? "text-primary-foreground/80" : "text-fg-3")} dir="ltr">{r.time}</span>
              </li>
            ))}
          </ul>
        </div>
      </Card>

      <div className="absolute -bottom-6 start-[-0.75rem] flex items-center gap-3 rounded-xl bg-card px-4 py-3 shadow-pop sm:start-[-2rem]">
        <span className="grid size-8 place-items-center rounded-full bg-[color-mix(in_srgb,var(--green)_12%,transparent)] text-success">
          <CheckIcon className="size-4" />
        </span>
        <div>
          <p className="font-semibold text-navy">{t.booked}</p>
          <p className="flex items-center gap-1 text-xs text-fg-3">
            <CalendarIcon className="size-3" />
            {t.bookedDetail}
          </p>
        </div>
      </div>
    </div>
  );
}
