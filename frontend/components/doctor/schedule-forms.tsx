"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { addAbsence, deleteAbsence, saveWorkingHours, savePrice } from "@/lib/api/availability";
import type { Absence, WorkingDay } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { Button, Card, CardHeader, EmptyState, Field, Input, Notice } from "../ui";
import { CalendarIcon, ClockIcon, XIcon } from "../icons";

type Text = { schedule: Dictionary["doctor"]["schedule"]; weekdays: string[]; common: Dictionary["common"] };
type Status = { tone: "emerald" | "rose"; text: string } | null;

function useSave(t: Text) {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<Status>(null);
  async function save(action: () => Promise<unknown>) {
    setBusy(true);
    setStatus(null);
    try {
      await action();
      setStatus({ tone: "emerald", text: t.common.saved });
    } catch (e) {
      setStatus({ tone: "rose", text: errorMessage(e, t.common.errors) });
    } finally {
      setBusy(false);
    }
  }
  return { busy, status, save };
}

export function WorkingHoursForm({ doctorId, initial, t }: { doctorId: string; initial: WorkingDay[]; t: Text }) {
  const [days, setDays] = useState(initial);
  const { busy, status, save } = useSave(t);
  const s = t.schedule;
  const update = (weekday: number, patch: Partial<WorkingDay>) => setDays((prev) => prev.map((d) => (d.weekday === weekday ? { ...d, ...patch } : d)));

  return (
    <Card>
      <CardHeader title={s.hours} icon={<ClockIcon className="size-5" />} />
      <form className="space-y-3 p-5" onSubmit={(e) => { e.preventDefault(); save(() => saveWorkingHours(doctorId, days)); }}>
        {days.map((d) => (
          <div key={d.weekday} className="flex flex-wrap items-center gap-3">
            <label className="flex w-36 items-center gap-2 text-sm font-medium text-slate-800">
              <input type="checkbox" checked={d.enabled} onChange={(e) => update(d.weekday, { enabled: e.target.checked })} className="size-4 accent-teal-600" />
              {t.weekdays[d.weekday - 1]}
            </label>
            {d.enabled ? (
              <div className="flex items-center gap-2" dir="ltr">
                <Input type="time" value={d.start} onChange={(e) => update(d.weekday, { start: e.target.value })} aria-label={`${t.weekdays[d.weekday - 1]} ${s.from}`} className="w-28" />
                <span className="text-slate-400">–</span>
                <Input type="time" value={d.end} onChange={(e) => update(d.weekday, { end: e.target.value })} aria-label={`${t.weekdays[d.weekday - 1]} ${s.to}`} className="w-28" />
              </div>
            ) : (
              <span className="text-sm text-slate-400">{s.closed}</span>
            )}
          </div>
        ))}
        <div className="flex items-center gap-3 pt-2">
          <Button type="submit" disabled={busy}>{busy ? t.common.saving : s.saveHours}</Button>
          {status && <Notice tone={status.tone}>{status.text}</Notice>}
        </div>
      </form>
    </Card>
  );
}

export function AbsencesEditor({ doctorId, initial, locale, t }: { doctorId: string; initial: Absence[]; locale: Locale; t: Text }) {
  const [items, setItems] = useState(initial);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [reason, setReason] = useState("");
  const { busy, status, save } = useSave(t);
  const s = t.schedule;

  return (
    <Card>
      <CardHeader title={s.absences} icon={<CalendarIcon className="size-5" />} />
      <div className="space-y-4 p-5">
        <p className="text-sm text-slate-600">{s.absencesHint}</p>
        {items.length === 0 ? (
          <EmptyState title={s.noAbsences} />
        ) : (
          <ul className="space-y-2">
            {items.map((a) => (
              <li key={a.id} className="flex items-center gap-3 rounded-xl bg-slate-50 px-4 py-3 text-sm">
                <span className="font-medium text-slate-900">{formatDate(locale, a.from)} → {formatDate(locale, a.to)}</span>
                <span className="text-slate-600">{a.reason}</span>
                <button type="button" aria-label={t.common.remove} className="ms-auto rounded-full p-1 text-slate-400 hover:bg-white hover:text-rose-600"
                  onClick={() => save(async () => { await deleteAbsence(doctorId, a.id); setItems((p) => p.filter((x) => x.id !== a.id)); })}>
                  <XIcon className="size-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
        <form className="grid gap-3 border-t border-slate-100 pt-4 sm:grid-cols-3"
          onSubmit={(e) => {
            e.preventDefault();
            save(async () => {
              const created = await addAbsence(doctorId, { from, to, reason });
              setItems((p) => [...p, created]);
              setFrom(""); setTo(""); setReason("");
            });
          }}>
          <Field label={s.absenceFrom}><Input type="date" required value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
          <Field label={s.absenceTo}><Input type="date" required min={from} value={to} onChange={(e) => setTo(e.target.value)} /></Field>
          <Field label={s.absenceReason}><Input required value={reason} onChange={(e) => setReason(e.target.value)} maxLength={100} /></Field>
          <div className="flex items-center gap-3 sm:col-span-3">
            <Button type="submit" variant="secondary" disabled={busy}>{s.addAbsence}</Button>
            {status && <Notice tone={status.tone}>{status.text}</Notice>}
          </div>
        </form>
      </div>
    </Card>
  );
}

export function PriceForm({ doctorId, initial, t }: { doctorId: string; initial: number; t: Text }) {
  const [price, setPrice] = useState(String(initial));
  const { busy, status, save } = useSave(t);
  const s = t.schedule;
  return (
    <Card>
      <CardHeader title={s.price} />
      <form className="space-y-4 p-5" onSubmit={(e) => { e.preventDefault(); save(() => savePrice(doctorId, Number(price))); }}>
        <Field label={`${s.price} (€)`} hint={s.priceHint}>
          <Input type="number" min={0} max={500} step={1} required value={price} onChange={(e) => setPrice(e.target.value)} className="w-32" dir="ltr" />
        </Field>
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={busy}>{busy ? t.common.saving : s.savePrice}</Button>
          {status && <Notice tone={status.tone}>{status.text}</Notice>}
        </div>
      </form>
    </Card>
  );
}
