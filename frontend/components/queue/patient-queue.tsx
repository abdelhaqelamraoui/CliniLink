"use client";

import { useEffect, useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { subscribeToQueue } from "@/lib/api/queues";
import type { QueueSnapshot } from "@/lib/api/types";
import { fill, formatTime } from "@/lib/format";
import { Badge } from "@/components/ui/badge";
import { Card, CardAction, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { LiveBadge } from "../common/live-badge";
import { Notice } from "../common/notice";
import { CheckIcon, QueueIcon } from "../icons";

type Text = { queue: Dictionary["patient"]["queue"]; entryStatus: Dictionary["entryStatus"]; live: string };

/**
 * A patient's live place in one queue. Live snapshots are public (no is_mine), so the patient's
 * row is recognised by its entry_id, which /queues/me returned.
 */
export function PatientQueue({ title, initial, myEntryId, locale, t }: {
  title: string;
  initial: QueueSnapshot;
  myEntryId: string;
  locale: Locale;
  t: Text;
}) {
  const [queue, setQueue] = useState(initial);
  const [updatedAt, setUpdatedAt] = useState(initial.updated_at);

  useEffect(() => {
    const ownerId = initial.doctor_id ?? initial.resource_id;
    if (!ownerId) return;
    return subscribeToQueue(initial.type, ownerId, initial.date, (snap) => {
      setQueue(snap);
      setUpdatedAt(snap.updated_at);
    });
  }, [initial.type, initial.doctor_id, initial.resource_id, initial.date]);

  const q = t.queue;
  const mine = [...queue.current, ...queue.waiting].find((e) => e.entry_id === myEntryId);
  const ahead = mine && mine.position > 0 ? mine.position - 1 : 0;
  const serving = queue.current[0];
  const time = new Intl.DateTimeFormat(locale === "ar" ? "ar-u-nu-latn" : "en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(updatedAt));

  return (
    <Card className="overflow-hidden">
      <CardHeader className="flex-wrap">
        <QueueIcon />
        <CardTitle>{title}</CardTitle>
        <CardAction>
          <span className="text-xs text-fg-3 tabular-nums">{fill(q.updated, { time })}</span>
          <LiveBadge label={t.live} />
        </CardAction>
      </CardHeader>

      {mine && (
        <div className="flex flex-col gap-3 border-b p-4">
          <div className="grid grid-cols-3 overflow-hidden rounded-md border text-center">
            <div className="px-2 py-3">
              <p className="text-xs text-fg-3">{q.nowServing}</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{serving ? `#${serving.position || "·"}` : "—"}</p>
            </div>
            <div className="border-x bg-[color-mix(in_srgb,var(--primary)_7%,transparent)] px-2 py-3">
              <p className="text-xs font-medium text-primary">{q.yourPosition}</p>
              <p className="mt-1 text-[32px] leading-none font-semibold tabular-nums text-primary">{mine.position === 0 ? "✓" : mine.position}</p>
            </div>
            <div className="px-2 py-3">
              <p className="text-xs text-fg-3">{q.estimated}</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums" dir="ltr">{formatTime(mine.scheduled_start)}</p>
            </div>
          </div>
          {mine.position === 0 ? (
            <Notice tone="success" title={q.yourTurn} />
          ) : (
            <p className="text-center text-ui font-medium text-primary">{fill(q.ahead, { n: ahead })}</p>
          )}
          {mine.checked_in ? (
            <p className="flex items-center justify-center gap-1.5 text-ui text-success"><CheckIcon className="size-3.5" />{q.checkedIn}</p>
          ) : (
            <Notice tone="warning">{q.notCheckedIn}</Notice>
          )}
        </div>
      )}

      <p className="px-4 pt-3 pb-1 text-2xs font-semibold tracking-[0.06em] text-fg-3 uppercase">{q.fullQueue}</p>
      <ol className="px-2 pb-2">
        {[...queue.current, ...queue.waiting].map((e) => {
          const isMe = e.entry_id === myEntryId;
          return (
            <li key={e.entry_id} className={cn("flex h-10 items-center gap-3 rounded-md px-2.5", isMe ? "bg-primary text-primary-foreground" : "hover:bg-surface-2")}>
              <span className={cn("w-10 font-semibold tabular-nums", isMe ? "text-primary-foreground" : "text-fg-4")}>{e.position === 0 ? "▶" : fill(q.position, { n: e.position })}</span>
              <span className="font-medium">{isMe ? q.you : q.patient}</span>
              <span className="ms-auto flex items-center gap-2.5">
                {e.status !== "WAITING" && <Badge variant={isMe ? "outline" : "blue"} className={isMe ? "border-primary-foreground/40 text-primary-foreground" : undefined}>{t.entryStatus[e.status]}</Badge>}
                <span className={cn("tabular-nums", isMe ? "text-primary-foreground/80" : "text-fg-3")} dir="ltr">{formatTime(e.scheduled_start)}</span>
              </span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
