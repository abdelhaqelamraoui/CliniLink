"use client";

import Link from "next/link";
import { useEffect, useState, useTransition } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { callNext, changeEntryStatus, getDoctorQueue, getResourceQueue, subscribeToQueue } from "@/lib/api/queues";
import type { EntryStatus, EntryView, QueueSnapshot } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { fill, formatTime } from "@/lib/format";
import { ALLOWED_TRANSITIONS } from "@/lib/queue-rules";
import type { Session } from "@/lib/session";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "../common/empty-state";
import { Notice } from "../common/notice";
import { IconAction } from "../common/row-actions";
import { CheckIcon, MonitorIcon, QueueIcon, StethoscopeIcon, TrashIcon } from "../icons";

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

  // Live: the public WebSocket says when the queue changes (a colleague, a check-in, a cancellation);
  // the snapshot it sends is anonymized, so fetch this manager's full view again.
  const ownerType = initial.type;
  const ownerId = initial.type === "DOCTOR" ? initial.doctor_id : initial.resource_id;
  const day = initial.date;
  useEffect(() => {
    if (!ownerId) return;
    let latest = 0;
    return subscribeToQueue(ownerType, ownerId, day, () => {
      const ticket = ++latest;
      const load = ownerType === "DOCTOR" ? getDoctorQueue : getResourceQueue;
      load(session, ownerId, day)
        .then((fresh) => { if (ticket === latest) setQueue(fresh); })
        .catch(() => { /* keep what is shown; the next change or action refreshes it */ });
    });
  }, [ownerType, ownerId, day, session]);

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
    <div className="grid items-start gap-4 lg:grid-cols-5">
      <Card className="lg:col-span-2">
        <CardHeader><StethoscopeIcon /><CardTitle>{t.queue.nowServing}</CardTitle></CardHeader>
        <CardContent className="flex flex-col gap-3">
          {queue.current.length === 0 && <p className="text-fg-3">{t.queue.nobodyServing}</p>}
          {queue.current.map((e) => (
            <div key={e.entry_id} className="rounded-md border border-[color-mix(in_srgb,var(--primary)_30%,transparent)] bg-[color-mix(in_srgb,var(--primary)_6%,transparent)] p-3">
              <div className="flex items-center gap-2">
                <p className="font-semibold">{e.patient_name ?? `#${e.entry_id.slice(-4)}`}</p>
                <Badge variant={e.status === "CALLED" ? "blue" : "accent"} className="ms-auto">{t.entryStatus[e.status]}</Badge>
              </div>
              <p className="mt-0.5 text-ui text-fg-2"><span dir="ltr" className="tabular-nums">{formatTime(e.scheduled_start)}</span></p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {can(e, "IN_CONSULTATION") && <Button size="sm" disabled={busy !== null} onClick={() => move(e, "IN_CONSULTATION")}>{t.queue.start}</Button>}
                {can(e, "DONE") && <Button size="sm" disabled={busy !== null} onClick={() => move(e, "DONE")}><CheckIcon />{t.queue.finish}</Button>}
                {can(e, "WAITING") && <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => move(e, "WAITING")}>{t.queue.backToWaiting}</Button>}
                {can(e, "REMOVED") && <Button size="sm" variant="ghost-destructive" disabled={busy !== null} onClick={() => move(e, "REMOVED")}>{t.queue.remove}</Button>}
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
          {error && <Notice tone="destructive">{error}</Notice>}
          {screenHref && (
            <Button asChild variant="ghost" size="sm" className="w-full">
              <Link href={screenHref} target="_blank"><MonitorIcon />{t.queue.screen}</Link>
            </Button>
          )}
        </CardContent>
      </Card>

      <Card className="overflow-hidden lg:col-span-3">
        <CardHeader>
          <QueueIcon />
          <CardTitle>{t.queue.waiting}</CardTitle>
          <CardAction><Badge>{fill(t.queue.waitingCount, { n: queue.waiting_count })}</Badge></CardAction>
        </CardHeader>
        {queue.waiting.length === 0 ? (
          <EmptyState icon={<QueueIcon />} title={t.queue.empty} />
        ) : (
          <ol className="divide-y divide-divider">
            {queue.waiting.map((e) => (
              <li key={e.entry_id} className="flex min-h-12 items-center gap-3 px-4 py-2 transition-colors hover:bg-surface-2">
                <span className="w-7 text-center text-base font-semibold tabular-nums text-fg-4">{e.position}</span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{e.patient_name ?? `#${e.entry_id.slice(-4)}`}</p>
                  <p className="text-xs text-fg-3"><span dir="ltr" className="tabular-nums">{formatTime(e.scheduled_start)}</span></p>
                </div>
                <Badge variant={e.checked_in ? "green" : "default"}>{e.checked_in ? t.queue.checkedIn : t.queue.notArrived}</Badge>
                {can(e, "REMOVED") && (
                  <IconAction label={`${t.queue.remove}: ${e.patient_name ?? `#${e.entry_id.slice(-4)}`}`} icon={<TrashIcon />} tone="danger"
                    disabled={busy !== null} onClick={() => move(e, "REMOVED")} />
                )}
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  );
}
