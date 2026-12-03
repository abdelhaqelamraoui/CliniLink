"use client";

import { useEffect, useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { subscribeToQueue } from "@/lib/api/queues";
import type { QueueSnapshot } from "@/lib/api/types";
import { fill, formatTime } from "@/lib/format";
import { Badge, Card, CardHeader, LiveDot, Notice } from "../ui";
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
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-5 py-4">
        <QueueIcon className="size-5 text-teal-600" />
        <h2 className="font-semibold text-slate-900">{title}</h2>
        <span className="ms-auto flex items-center gap-3">
          <span className="text-xs text-slate-500">{fill(q.updated, { time })}</span>
          <LiveDot label={t.live} />
        </span>
      </div>

      {mine && (
        <div className="space-y-4 p-5">
          <div className="grid grid-cols-3 gap-2 rounded-2xl bg-slate-50 p-4 text-center">
            <div>
              <p className="text-xs text-slate-500">{q.nowServing}</p>
              <p className="mt-1 text-3xl font-bold tabular-nums text-slate-900">{serving ? `#${serving.position || "·"}` : "—"}</p>
            </div>
            <div className="rounded-xl bg-white py-2 shadow-sm ring-1 ring-teal-100">
              <p className="text-xs font-medium text-teal-700">{q.yourPosition}</p>
              <p className="mt-1 text-4xl font-bold tabular-nums text-teal-700">{mine.position === 0 ? "✓" : mine.position}</p>
            </div>
            <div>
              <p className="text-xs text-slate-500">{q.estimated}</p>
              <p className="mt-1 text-3xl font-bold tabular-nums text-slate-900" dir="ltr">{formatTime(mine.scheduled_start)}</p>
            </div>
          </div>
          {mine.position === 0 ? (
            <Notice tone="emerald" title={q.yourTurn} />
          ) : (
            <p className="text-center text-sm font-medium text-teal-700">{fill(q.ahead, { n: ahead })}</p>
          )}
          {mine.checked_in ? (
            <p className="flex items-center justify-center gap-1.5 text-sm text-emerald-700"><CheckIcon className="size-4" />{q.checkedIn}</p>
          ) : (
            <Notice tone="amber">{q.notCheckedIn}</Notice>
          )}
        </div>
      )}

      <CardHeader title={q.fullQueue} />
      <ol className="divide-y divide-slate-100">
        {[...queue.current, ...queue.waiting].map((e) => {
          const isMe = e.entry_id === myEntryId;
          return (
            <li key={e.entry_id} className={`flex items-center gap-4 px-5 py-3 text-sm ${isMe ? "bg-teal-600 text-white" : ""}`}>
              <span className={`w-10 font-bold tabular-nums ${isMe ? "text-white" : "text-slate-400"}`}>{e.position === 0 ? "▶" : fill(q.position, { n: e.position })}</span>
              <span className="font-medium">{isMe ? q.you : q.patient}</span>
              <span className="ms-auto flex items-center gap-3">
                {e.status !== "WAITING" && <Badge tone={isMe ? "teal" : "sky"}>{t.entryStatus[e.status]}</Badge>}
                <span className={`tabular-nums ${isMe ? "text-teal-50" : "text-slate-500"}`} dir="ltr">{formatTime(e.scheduled_start)}</span>
              </span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
