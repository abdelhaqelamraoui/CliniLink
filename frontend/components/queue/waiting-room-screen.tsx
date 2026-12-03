"use client";

import { useEffect, useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { subscribeToQueue } from "@/lib/api/queues";
import type { QueueSnapshot, QueueType } from "@/lib/api/types";
import { fill, formatTime } from "@/lib/format";
import { LogoMark } from "../logo";

/** Full-screen display for the waiting room. Public and anonymized: positions and times only. */
export function WaitingRoomScreen({ type, ownerId, date, title, subtitle, t }: {
  type: QueueType;
  ownerId: string;
  date: string;
  title: string;
  subtitle: string;
  t: Dictionary["screen"];
}) {
  const [queue, setQueue] = useState<QueueSnapshot | null>(null);
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => subscribeToQueue(type, ownerId, date, setQueue), [type, ownerId, date]);
  useEffect(() => {
    // The clock starts on the client only, so server and client HTML match.
    const tick = () => setNow(new Date());
    const first = setTimeout(tick, 0);
    const id = setInterval(tick, 10_000);
    return () => { clearTimeout(first); clearInterval(id); };
  }, []);

  const serving = queue?.current ?? [];
  const next = queue?.waiting.slice(0, 6) ?? [];

  return (
    <div className="flex min-h-dvh flex-col bg-slate-950 p-6 text-white sm:p-10">
      <header className="flex items-center gap-4">
        <LogoMark id="screen" className="size-12" />
        <div>
          <p className="text-sm uppercase tracking-widest text-teal-300">{subtitle}</p>
          <h1 className="text-2xl font-semibold sm:text-4xl">{title}</h1>
        </div>
        <div className="ms-auto text-end">
          <p className="text-3xl font-bold tabular-nums sm:text-5xl" dir="ltr">
            {now ? now.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Paris" }) : "--:--"}
          </p>
          <p className="mt-1 inline-flex items-center gap-2 text-sm text-emerald-300">
            <span className="size-2 animate-pulse rounded-full bg-emerald-400" />{t.live}
          </p>
        </div>
      </header>

      <main className="mt-10 grid flex-1 gap-8 lg:grid-cols-5">
        <section className="flex flex-col justify-center rounded-3xl bg-gradient-to-br from-teal-600 to-sky-700 p-10 text-center lg:col-span-3" aria-live="polite">
          <p className="text-xl uppercase tracking-widest text-teal-100 sm:text-2xl">{t.nowServing}</p>
          {serving.length > 0 ? (
            serving.map((e) => (
              <p key={e.entry_id} className="mt-6 text-7xl font-bold tabular-nums sm:text-9xl" dir="ltr">{formatTime(e.scheduled_start)}</p>
            ))
          ) : (
            <p className="mt-6 text-3xl font-semibold text-teal-50 sm:text-4xl">{t.noOne}</p>
          )}
        </section>

        <section className="rounded-3xl bg-slate-900 p-8 lg:col-span-2">
          <div className="flex items-baseline justify-between">
            <h2 className="text-xl uppercase tracking-widest text-slate-400">{t.next}</h2>
            {queue && <p className="text-lg text-slate-300">{fill(t.waitingCount, { n: queue.waiting_count })}</p>}
          </div>
          <ol className="mt-6 space-y-3">
            {next.map((e) => (
              <li key={e.entry_id} className="flex items-center gap-5 rounded-2xl bg-slate-800/70 px-5 py-4">
                <span className="text-3xl font-bold tabular-nums text-teal-300">{e.position}</span>
                <span className="text-lg text-slate-300">{t.estimated}</span>
                <span className="ms-auto text-3xl font-semibold tabular-nums" dir="ltr">{formatTime(e.scheduled_start)}</span>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="mt-8 text-center text-sm text-slate-500">{t.privacy}</footer>
    </div>
  );
}
