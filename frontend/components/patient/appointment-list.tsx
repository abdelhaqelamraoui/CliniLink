"use client";

import { useEffect, useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { cancelAppointment, rescheduleAppointment } from "@/lib/api/appointments";
import { getSlots } from "@/lib/api/availability";
import { rateAppointment } from "@/lib/api/ratings";
import type { Appointment, Slot } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatDate, formatTime } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Button, ButtonLink, Card, EmptyState, Field, Notice, Textarea } from "../ui";
import { CalendarIcon, StarIcon } from "../icons";
import { AppointmentSummary } from "./appointment-summary";

type Text = Pick<Dictionary, "specialties" | "appointmentStatus" | "common"> & { appointments: Dictionary["patient"]["appointments"] };
type Panel = { id: string; kind: "cancel" | "reschedule" | "rate" } | null;

export function AppointmentList({ initial, today, session, locale, t }: {
  initial: Appointment[];
  today: string;
  session: Session;
  locale: Locale;
  t: Text;
}) {
  const [items, setItems] = useState(initial);
  const [tab, setTab] = useState<"upcoming" | "past">("upcoming");
  const [panel, setPanel] = useState<Panel>(null);
  const [message, setMessage] = useState<{ id: string; tone: "emerald" | "rose"; text: string } | null>(null);
  const a = t.appointments;

  const isUpcoming = (x: Appointment) => (x.status === "CONFIRMED" || x.status === "CHECKED_IN") && x.start.slice(0, 10) >= today;
  const list = items
    .filter((x) => (tab === "upcoming" ? isUpcoming(x) : !isUpcoming(x)))
    .sort((x, y) => (tab === "upcoming" ? x.start.localeCompare(y.start) : y.start.localeCompare(x.start)));

  const replace = (updated: Appointment) => setItems((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
  const done = (id: string, text: string) => { setPanel(null); setMessage({ id, tone: "emerald", text }); };
  const failed = (id: string, e: unknown) => setMessage({ id, tone: "rose", text: errorMessage(e, t.common.errors) });

  return (
    <div className="space-y-5">
      <div className="inline-flex rounded-full bg-slate-100 p-1" role="tablist">
        {(["upcoming", "past"] as const).map((key) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            onClick={() => { setTab(key); setPanel(null); }}
            className={`rounded-full px-4 py-1.5 text-sm font-semibold transition ${tab === key ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"}`}
          >
            {a[key]}
          </button>
        ))}
      </div>

      {list.length === 0 ? (
        <Card>
          <EmptyState
            icon={<CalendarIcon className="size-6" />}
            title={tab === "upcoming" ? a.emptyUpcoming : a.emptyPast}
            action={<ButtonLink href={`/${locale}/patient/doctors`} size="sm">{a.bookNew}</ButtonLink>}
          />
        </Card>
      ) : (
        <ul className="space-y-4">
          {list.map((x) => (
            <li key={x.id}>
              <Card className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <AppointmentSummary a={x} locale={locale} t={t} />
                  <div className="flex flex-wrap gap-2">
                    {isUpcoming(x) && x.start.slice(0, 10) === today && (
                      <ButtonLink href={`/${locale}/patient/queue`} size="sm">{a.viewQueue}</ButtonLink>
                    )}
                    {isUpcoming(x) && (
                      <>
                        <Button size="sm" variant="secondary" onClick={() => setPanel({ id: x.id, kind: "reschedule" })}>{a.reschedule}</Button>
                        <Button size="sm" variant="danger" onClick={() => setPanel({ id: x.id, kind: "cancel" })}>{a.cancel}</Button>
                      </>
                    )}
                    {x.hasReport && <ButtonLink href={`/${locale}/patient/reports`} size="sm" variant="secondary">{a.viewReport}</ButtonLink>}
                    {x.status === "COMPLETED" && !x.rated && (
                      <Button size="sm" variant="secondary" onClick={() => setPanel({ id: x.id, kind: "rate" })}><StarIcon className="size-4" />{a.rate}</Button>
                    )}
                    {x.status === "COMPLETED" && x.rated && <span className="px-2 py-1.5 text-sm font-medium text-emerald-700">✓ {a.rated}</span>}
                  </div>
                </div>

                {message?.id === x.id && <div className="mt-4"><Notice tone={message.tone}>{message.text}</Notice></div>}

                {panel?.id === x.id && panel.kind === "cancel" && (
                  <CancelPanel t={t} onClose={() => setPanel(null)} onConfirm={async () => {
                    try { replace(await cancelAppointment(session, x.id)); done(x.id, a.cancelled); } catch (e) { failed(x.id, e); }
                  }} />
                )}
                {panel?.id === x.id && panel.kind === "reschedule" && (
                  <ReschedulePanel appointment={x} locale={locale} t={t} onClose={() => setPanel(null)} onPick={async (start) => {
                    try { replace(await rescheduleAppointment(session, x.id, start)); done(x.id, a.rescheduled); } catch (e) { failed(x.id, e); }
                  }} />
                )}
                {panel?.id === x.id && panel.kind === "rate" && (
                  <RatePanel t={t} onClose={() => setPanel(null)} onSend={async (stars, comment) => {
                    try { await rateAppointment(session, { appointmentId: x.id, stars, comment }); replace({ ...x, rated: true }); done(x.id, a.thanks); } catch (e) { failed(x.id, e); }
                  }} />
                )}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function CancelPanel({ t, onClose, onConfirm }: { t: Text; onClose: () => void; onConfirm: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  return (
    <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-4" role="alertdialog" aria-label={t.appointments.cancelTitle}>
      <p className="font-semibold text-rose-900">{t.appointments.cancelTitle}</p>
      <p className="mt-1 text-sm text-rose-800">{t.appointments.cancelText}</p>
      <div className="mt-3 flex gap-2">
        <Button size="sm" variant="danger" disabled={busy} onClick={async () => { setBusy(true); await onConfirm(); setBusy(false); }}>{t.appointments.confirmCancel}</Button>
        <Button size="sm" variant="ghost" onClick={onClose}>{t.appointments.keep}</Button>
      </div>
    </div>
  );
}

function ReschedulePanel({ appointment, locale, t, onClose, onPick }: {
  appointment: Appointment;
  locale: Locale;
  t: Text;
  onClose: () => void;
  onPick: (start: string) => Promise<void>;
}) {
  const [slots, setSlots] = useState<Slot[] | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    getSlots(appointment.doctorId, 5).then((s) => active && setSlots(s));
    return () => { active = false; };
  }, [appointment.doctorId]);
  const byDay = new Map<string, Slot[]>();
  for (const s of slots ?? []) if (s.available) byDay.set(s.start.slice(0, 10), [...(byDay.get(s.start.slice(0, 10)) ?? []), s]);

  return (
    <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4">
      <div className="flex items-center justify-between">
        <p className="font-semibold text-slate-900">{t.appointments.rescheduleTitle}</p>
        <Button size="sm" variant="ghost" onClick={onClose}>{t.common.close}</Button>
      </div>
      {slots === null ? (
        <p className="mt-3 text-sm text-slate-500">{t.common.loading}</p>
      ) : (
        <div className="mt-3 space-y-3">
          {[...byDay].map(([day, daySlots]) => (
            <div key={day} className="flex flex-wrap items-center gap-2">
              <span className="w-28 text-sm font-medium text-slate-700">{formatDate(locale, day)}</span>
              {daySlots.map((s) => (
                <button key={s.start} type="button" disabled={busy} dir="ltr"
                  onClick={async () => { setBusy(true); await onPick(s.start); setBusy(false); }}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-sm tabular-nums text-slate-800 hover:border-teal-400 disabled:opacity-50">
                  {formatTime(s.start)}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function RatePanel({ t, onClose, onSend }: { t: Text; onClose: () => void; onSend: (stars: number, comment: string) => Promise<void> }) {
  const [stars, setStars] = useState(0);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <div className="mt-4 space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
      <p className="font-semibold text-slate-900">{t.appointments.rateTitle}</p>
      <div className="flex gap-1" role="radiogroup" aria-label={t.appointments.rateTitle} dir="ltr">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" role="radio" aria-checked={stars === n} aria-label={`${n}/5`} onClick={() => setStars(n)}
            className="rounded p-0.5 focus-visible:outline-2 focus-visible:outline-amber-500">
            <svg viewBox="0 0 20 20" className={`size-8 ${n <= stars ? "fill-amber-400" : "fill-slate-200 hover:fill-amber-200"}`}><path d="m10 1.8 2.5 5.2 5.7.8-4.1 4 1 5.6L10 14.7l-5.1 2.7 1-5.6-4.1-4 5.7-.8z" /></svg>
          </button>
        ))}
      </div>
      <Field label={t.appointments.rateComment}>
        <Textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={2} maxLength={500} />
      </Field>
      <div className="flex gap-2">
        <Button size="sm" disabled={stars === 0 || busy} onClick={async () => { setBusy(true); await onSend(stars, comment.trim()); setBusy(false); }}>{t.appointments.sendRating}</Button>
        <Button size="sm" variant="ghost" onClick={onClose}>{t.common.cancel}</Button>
      </div>
    </div>
  );
}

