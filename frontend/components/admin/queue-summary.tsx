import Link from "next/link";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { QueueSnapshot } from "@/lib/api/types";
import { fill, formatTime } from "@/lib/format";
import { Badge, Card, buttonClass } from "../ui";
import { BuildingIcon, MonitorIcon, StethoscopeIcon } from "../icons";

/**
 * A React key for a queue. `queue_id` is null until the queue is opened, so it cannot be the key:
 * the owner (doctor or resource) and the date identify the queue either way.
 */
export const queueKey = (q: QueueSnapshot) => `${q.type}:${q.doctor_id ?? q.resource_id}:${q.date}`;

/** One queue on the back-office board: who is being served, how many wait. */
export function QueueSummary({ queue, name, locale, t }: {
  queue: QueueSnapshot;
  name: string;
  locale: Locale;
  t: Dictionary["admin"]["queues"];
}) {
  const serving = queue.current[0];
  const owner = queue.doctor_id ?? queue.resource_id;
  const Icon = queue.type === "DOCTOR" ? StethoscopeIcon : BuildingIcon;
  return (
    <Card className="flex flex-col p-5">
      <div className="flex items-center gap-3">
        <span className="grid size-10 place-items-center rounded-xl bg-teal-50 text-teal-700"><Icon className="size-5" /></span>
        <p className="min-w-0 flex-1 truncate font-semibold text-slate-900">{name}</p>
        <Badge tone={queue.waiting_count > 2 ? "amber" : "teal"}>{fill(t.waiting, { n: queue.waiting_count })}</Badge>
      </div>
      <p className="mt-4 text-xs text-slate-500">{t.nowServing}</p>
      <p className="font-medium text-slate-900">
        {serving ? <>{serving.patient_name} · <span dir="ltr">{formatTime(serving.scheduled_start)}</span></> : t.nobody}
      </p>
      <div className="mt-4 flex gap-2">
        {queue.queue_id && (
          <Link href={`/${locale}/admin/queues/${queue.queue_id}`} className={buttonClass({ size: "sm" })}>{t.manage}</Link>
        )}
        <Link href={`/${locale}/screen/${queue.type === "DOCTOR" ? "doctors" : "resources"}/${owner}`} target="_blank" className={buttonClass({ size: "sm", variant: "ghost" })}>
          <MonitorIcon className="size-4" />{t.screen}
        </Link>
      </div>
    </Card>
  );
}
