"use client";

import Link from "next/link";
import { useState, useTransition } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { callNext, changeEntryStatus } from "@/lib/api/queues";
import type { EntryStatus, EntryView, QueueSnapshot } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { fill, formatTime } from "@/lib/format";
import { ALLOWED_TRANSITIONS } from "@/lib/queue-rules";
import type { Session } from "@/lib/session";
import { Badge, Button, Card, CardHeader, EmptyState, Notice, buttonClass } from "../ui";
import { CheckIcon, MonitorIcon, QueueIcon, StethoscopeIcon } from "../icons";

export interface QueueManagerText {
  queue: Dictionary["doctor"]["queue"];
  entryStatus: Dictionary["entryStatus"];
  errors: Dictionary["common"]["errors"];
}

/** Call-next and status changes for one queue (the queue's doctor, staff and admins). */
export function QueueManager({ initial, session, t, screenHref }: {
  initial: QueueSnapshot;
  session: Session;
  t: QueueManagerText;
  screenHref?: string;
}) {
  const [queue, setQueue] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null); // entry id or "next"
  const [, startTransition] = useTransition();

  // TODO(api): also subscribe to the WebSocket (subscribeToQueue) so changes made by a colleague
  // or by an appointment event show up here without reloading.

  function run(key: string, action: () => Promise<QueueSnapshot>) {
    setBusy(key);
    setError(null);
    startTransition(async () => {
      try {
        setQueue(await action());
      } catch (e) {
        setError(errorMessage(e, t.errors));
      } finally {
        setBusy(null);
      }
    });
  }

  const queueId = queue.queue_id;
  const move = (entry: EntryView, status: EntryStatus) =>
    queueId && run(entry.entry_id, () => changeEntryStatus(session, queueId, entry.entry_id, status));
  const can = (entry: EntryView, status: EntryStatus) => ALLOWED_TRANSITIONS[entry.status].includes(status);

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      <Card className="lg:col-span-2">
        <CardHeader title={t.queue.nowServing} icon={<StethoscopeIcon className="size-5" />} />
        <div className="space-y-3 p-5">
          {queue.current.length === 0 && <p className="text-sm text-slate-500">{t.queue.nobodyServing}</p>}
          {queue.current.map((e) => (
            <div key={e.entry_id} className="rounded-xl border border-teal-200 bg-teal-50/60 p-4">
              <div className="flex items-center gap-2">
                <p className="font-semibold text-slate-900">{e.patient_name ?? `#${e.entry_id.slice(-4)}`}</p>
                <Badge tone={e.status === "CALLED" ? "sky" : "teal"} className="ms-auto">{t.entryStatus[e.status]}</Badge>
              </div>
              <p className="mt-1 text-sm text-slate-600"><span dir="ltr">{formatTime(e.scheduled_start)}</span></p>
              <div className="mt-3 flex flex-wrap gap-2">
                {can(e, "IN_CONSULTATION") && <Button size="sm" disabled={busy !== null} onClick={() => move(e, "IN_CONSULTATION")}>{t.queue.start}</Button>}
                {can(e, "DONE") && <Button size="sm" disabled={busy !== null} onClick={() => move(e, "DONE")}><CheckIcon className="size-4" />{t.queue.finish}</Button>}
                {can(e, "WAITING") && <Button size="sm" variant="secondary" disabled={busy !== null} onClick={() => move(e, "WAITING")}>{t.queue.backToWaiting}</Button>}
                {can(e, "REMOVED") && <Button size="sm" variant="danger" disabled={busy !== null} onClick={() => move(e, "REMOVED")}>{t.queue.remove}</Button>}
              </div>
            </div>
          ))}
          <Button
            size="lg"
            className="w-full"
            disabled={busy !== null || queue.waiting_count === 0 || !queueId}
            onClick={() => queueId && run("next", async () => (await callNext(session, queueId)).queue)}
          >
            {busy === "next" ? t.queue.calling : t.queue.callNext}
          </Button>
          {error && <Notice tone="rose">{error}</Notice>}
          {screenHref && (
            <Link href={screenHref} target="_blank" className={buttonClass({ variant: "ghost", size: "sm" }, "w-full")}>
              <MonitorIcon className="size-4" />
              {t.queue.screen}
            </Link>
          )}
        </div>
      </Card>

      <Card className="lg:col-span-3">
        <CardHeader
          title={t.queue.waiting}
          icon={<QueueIcon className="size-5" />}
          action={<Badge tone="teal">{fill(t.queue.waitingCount, { n: queue.waiting_count })}</Badge>}
        />
        {queue.waiting.length === 0 ? (
          <EmptyState icon={<QueueIcon className="size-6" />} title={t.queue.empty} />
        ) : (
          <ol className="divide-y divide-slate-100">
            {queue.waiting.map((e) => (
              <li key={e.entry_id} className="flex items-center gap-4 px-5 py-3">
                <span className="w-8 text-center text-lg font-bold tabular-nums text-slate-400">{e.position}</span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-slate-900">{e.patient_name ?? `#${e.entry_id.slice(-4)}`}</p>
                  <p className="text-sm text-slate-500"><span dir="ltr">{formatTime(e.scheduled_start)}</span></p>
                </div>
                <Badge tone={e.checked_in ? "emerald" : "slate"}>{e.checked_in ? t.queue.checkedIn : t.queue.notArrived}</Badge>
                {can(e, "REMOVED") && (
                  <Button size="sm" variant="ghost" disabled={busy !== null} onClick={() => move(e, "REMOVED")} aria-label={`${t.queue.remove}: ${e.patient_name ?? ""}`}>
                    {t.queue.remove}
                  </Button>
                )}
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  );
}
