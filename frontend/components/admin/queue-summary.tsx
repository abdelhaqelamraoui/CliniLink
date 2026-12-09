import Link from "next/link";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { QueueSnapshot } from "@/lib/api/types";
import { fill, formatTime } from "@/lib/format";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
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
    <Card className="gap-3.5 p-3.5 transition-[border-color,box-shadow] hover:border-border-strong hover:shadow-[0_4px_12px_-6px_rgba(0,0,0,0.1)]">
      <div className="flex items-center gap-2.5">
        <span className="grid size-7 shrink-0 place-items-center rounded-md bg-[color-mix(in_srgb,var(--primary)_12%,transparent)] text-primary"><Icon className="size-4" /></span>
        <p className="min-w-0 flex-1 truncate font-medium">{name}</p>
        <Badge variant={queue.waiting_count > 2 ? "amber" : "default"}>{fill(t.waiting, { n: queue.waiting_count })}</Badge>
      </div>
      <div>
        <p className="text-xs text-fg-3">{t.nowServing}</p>
        <p className="mt-0.5 font-medium">
          {serving ? <>{serving.patient_name} · <span dir="ltr" className="tabular-nums">{formatTime(serving.scheduled_start)}</span></> : <span className="text-fg-3">{t.nobody}</span>}
        </p>
      </div>
      <div className="flex gap-1.5 border-t border-divider pt-3">
        {queue.queue_id && (
          <Button asChild size="sm"><Link href={`/${locale}/admin/queues/${queue.queue_id}`}>{t.manage}</Link></Button>
        )}
        <Button asChild size="sm" variant="ghost">
          <Link href={`/${locale}/screen/${queue.type === "DOCTOR" ? "doctors" : "resources"}/${owner}`} target="_blank"><MonitorIcon />{t.screen}</Link>
        </Button>
      </div>
    </Card>
  );
}
