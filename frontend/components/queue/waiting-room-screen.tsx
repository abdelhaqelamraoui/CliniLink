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

  // The template's dark theme: a display board reads best light-on-dark.
  return (
    <div className="dark flex min-h-dvh flex-col bg-background p-6 text-foreground sm:p-10">
      <header className="flex items-center gap-4">
        <LogoMark id="screen" className="size-11" />
        <div>
          <p className="text-xs font-semibold tracking-[0.12em] text-primary uppercase">{subtitle}</p>
          <h1 className="text-2xl font-semibold tracking-[-0.02em] sm:text-4xl">{title}</h1>
        </div>
        <div className="ms-auto text-end">
          <p className="text-3xl font-semibold tabular-nums sm:text-5xl" dir="ltr">
            {now ? now.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Paris" }) : "--:--"}
          </p>
          <p className="mt-1 inline-flex items-center gap-2 text-sm text-success">
            <span className="size-2 animate-pulse rounded-full bg-success" />{t.live}
          </p>
        </div>
      </header>

      <main className="mt-10 grid flex-1 gap-6 lg:grid-cols-5">
        <section className="flex flex-col justify-center rounded-xl border bg-card p-10 text-center lg:col-span-3" aria-live="polite">
          <p className="text-xl tracking-[0.12em] text-fg-2 uppercase sm:text-2xl">{t.nowServing}</p>
          {serving.length > 0 ? (
            serving.map((e) => (
              <p key={e.entry_id} className="mt-6 text-7xl font-semibold tracking-[-0.03em] text-primary tabular-nums sm:text-9xl" dir="ltr">{formatTime(e.scheduled_start)}</p>
            ))
          ) : (
            <p className="mt-6 text-3xl font-semibold text-fg-2 sm:text-4xl">{t.noOne}</p>
          )}
        </section>

        <section className="rounded-xl border bg-card p-8 lg:col-span-2">
          <div className="flex items-baseline justify-between">
            <h2 className="text-xl tracking-[0.12em] text-fg-3 uppercase">{t.next}</h2>
            {queue && <p className="text-lg text-fg-2">{fill(t.waitingCount, { n: queue.waiting_count })}</p>}
          </div>
          <ol className="mt-6 space-y-2.5">
            {next.map((e) => (
              <li key={e.entry_id} className="flex items-center gap-5 rounded-lg bg-surface-2 px-5 py-4">
                <span className="text-3xl font-semibold text-primary tabular-nums">{e.position}</span>
                <span className="text-lg text-fg-2">{t.estimated}</span>
                <span className="ms-auto text-3xl font-semibold tabular-nums" dir="ltr">{formatTime(e.scheduled_start)}</span>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="mt-8 text-center text-sm text-fg-3">{t.privacy}</footer>
    </div>
  );
}
