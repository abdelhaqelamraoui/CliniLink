"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { addAbsence, deleteAbsence, saveWorkingHours, savePrice } from "@/lib/api/availability";
import type { Absence, WorkingDay } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { EmptyState } from "../common/empty-state";
import { Field } from "../common/field";
import { Notice } from "../common/notice";
import { IconAction, RowActions } from "../common/row-actions";
import { CalendarIcon, ClockIcon, TrashIcon } from "../icons";

type Text = { schedule: Dictionary["doctor"]["schedule"]; weekdays: string[]; common: Dictionary["common"] };
type Status = { tone: "success" | "destructive"; text: string } | null;

function useSave(t: Text) {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<Status>(null);
  async function save(action: () => Promise<unknown>) {
    setBusy(true);
    setStatus(null);
    try {
      await action();
      setStatus({ tone: "success", text: t.common.saved });
    } catch (e) {
      setStatus({ tone: "destructive", text: errorMessage(e, t.common.errors) });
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
      <CardHeader><ClockIcon /><CardTitle>{s.hours}</CardTitle></CardHeader>
      <form onSubmit={(e) => { e.preventDefault(); save(() => saveWorkingHours(doctorId, days)); }}>
        <ul className="divide-y divide-divider">
          {days.map((d) => (
            <li key={d.weekday} className="flex min-h-12 flex-wrap items-center gap-3 px-4 py-2">
              <label className="flex w-36 cursor-pointer items-center gap-2.5 font-medium">
                <Checkbox checked={d.enabled} onCheckedChange={(checked) => update(d.weekday, { enabled: checked === true })} />
                {t.weekdays[d.weekday - 1]}
              </label>
              {d.enabled ? (
                <div className="flex items-center gap-2" dir="ltr">
                  <Input type="time" value={d.start} onChange={(e) => update(d.weekday, { start: e.target.value })} aria-label={`${t.weekdays[d.weekday - 1]} ${s.from}`} className="w-28 tabular-nums" />
                  <span className="text-fg-4">–</span>
                  <Input type="time" value={d.end} onChange={(e) => update(d.weekday, { end: e.target.value })} aria-label={`${t.weekdays[d.weekday - 1]} ${s.to}`} className="w-28 tabular-nums" />
                </div>
              ) : (
                <span className="text-fg-4">{s.closed}</span>
              )}
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap items-center gap-3 border-t px-4 py-3">
          <Button type="submit" disabled={busy}>{busy ? t.common.saving : s.saveHours}</Button>
          {status && <Notice tone={status.tone} className="w-auto flex-1">{status.text}</Notice>}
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
      <CardHeader><CalendarIcon /><CardTitle>{s.absences}</CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-3.5">
        <p className="text-ui text-fg-2">{s.absencesHint}</p>
        {items.length === 0 ? (
          <div className="rounded-md border border-dashed"><EmptyState size="sm" icon={<CalendarIcon />} title={s.noAbsences} /></div>
        ) : (
          <ul className="divide-y divide-divider rounded-md border">
            {items.map((a) => (
              <li key={a.id} className="flex items-center gap-3 px-3 py-2">
                <span className="font-medium">{formatDate(locale, a.from)} → {formatDate(locale, a.to)}</span>
                <span className="text-fg-2">{a.reason}</span>
                <RowActions className="ms-auto">
                  <IconAction label={t.common.remove} icon={<TrashIcon />} tone="danger"
                    onClick={() => save(async () => { await deleteAbsence(doctorId, a.id); setItems((p) => p.filter((x) => x.id !== a.id)); })} />
                </RowActions>
              </li>
            ))}
          </ul>
        )}
        <form className="grid gap-3 border-t pt-3.5 sm:grid-cols-3"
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
          <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
            <Button type="submit" variant="outline" disabled={busy}>{s.addAbsence}</Button>
            {status && <Notice tone={status.tone} className="w-auto flex-1">{status.text}</Notice>}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

export function PriceForm({ doctorId, initial, t }: { doctorId: string; initial: number; t: Text }) {
  const [price, setPrice] = useState(String(initial));
  const { busy, status, save } = useSave(t);
  const s = t.schedule;
  return (
    <Card>
      <CardHeader><CardTitle>{s.price}</CardTitle></CardHeader>
      <CardContent>
        <form className="flex flex-col gap-3.5" onSubmit={(e) => { e.preventDefault(); save(() => savePrice(doctorId, Number(price))); }}>
          <Field label={`${s.price} (€)`} hint={s.priceHint}>
            <Input type="number" min={0} max={500} step={1} required value={price} onChange={(e) => setPrice(e.target.value)} className="w-32 tabular-nums" dir="ltr" />
          </Field>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={busy}>{busy ? t.common.saving : s.savePrice}</Button>
            {status && <Notice tone={status.tone} className="w-auto flex-1">{status.text}</Notice>}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
