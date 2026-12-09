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
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState } from "../common/empty-state";
import { Field } from "../common/field";
import { Notice } from "../common/notice";
import { IconAction, RowActions } from "../common/row-actions";
import { CalendarIcon, CheckIcon, QueueIcon, ReportIcon, StarIcon, XIcon } from "../icons";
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
  const [message, setMessage] = useState<{ id: string; tone: "success" | "destructive"; text: string } | null>(null);
  const a = t.appointments;

  const isUpcoming = (x: Appointment) => (x.status === "CONFIRMED" || x.status === "CHECKED_IN") && x.start.slice(0, 10) >= today;
  const list = items
    .filter((x) => (tab === "upcoming" ? isUpcoming(x) : !isUpcoming(x)))
    .sort((x, y) => (tab === "upcoming" ? x.start.localeCompare(y.start) : y.start.localeCompare(x.start)));

  const replace = (updated: Appointment) => setItems((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
  const done = (id: string, text: string) => { setPanel(null); setMessage({ id, tone: "success", text }); };
  const failed = (id: string, e: unknown) => setMessage({ id, tone: "destructive", text: errorMessage(e, t.common.errors) });

  return (
    <div className="space-y-4">
      <Tabs value={tab} onValueChange={(value) => { setTab(value as "upcoming" | "past"); setPanel(null); }}>
        <TabsList variant="line" className="h-9 w-full justify-start border-b p-0">
          {(["upcoming", "past"] as const).map((key) => (
            <TabsTrigger key={key} value={key} className="flex-none px-2.5">{a[key]}</TabsTrigger>
          ))}
        </TabsList>
      </Tabs>

      {list.length === 0 ? (
        <Card>
          <EmptyState
            icon={<CalendarIcon />}
            title={tab === "upcoming" ? a.emptyUpcoming : a.emptyPast}
            action={<Button asChild size="sm"><Link href={`/${locale}/patient/doctors`}>{a.bookNew}</Link></Button>}
          />
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <ul className="divide-y">
          {list.map((x) => (
            <li key={x.id} className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <AppointmentSummary a={x} locale={locale} t={t} />
                <RowActions className="flex-wrap">
                  {isUpcoming(x) && x.start.slice(0, 10) === today && (
                    <IconAction label={a.viewQueue} icon={<QueueIcon />} tone="primary" href={`/${locale}/patient/queue`} />
                  )}
                  {isUpcoming(x) && (
                    <>
                      <IconAction label={a.reschedule} icon={<CalendarIcon />} tone="primary" onClick={() => setPanel({ id: x.id, kind: "reschedule" })} />
                      <IconAction label={a.cancel} icon={<XIcon />} tone="danger" onClick={() => setPanel({ id: x.id, kind: "cancel" })} />
                    </>
                  )}
                  {x.hasReport && <IconAction label={a.viewReport} icon={<ReportIcon />} href={`/${locale}/patient/reports`} />}
                  {x.status === "COMPLETED" && !x.rated && (
                    <IconAction label={a.rate} icon={<StarIcon />} tone="warning" onClick={() => setPanel({ id: x.id, kind: "rate" })} />
                  )}
                  {x.status === "COMPLETED" && x.rated && <span className="inline-flex items-center gap-1 px-2 text-ui font-medium text-success"><CheckIcon className="size-3.5" />{a.rated}</span>}
                </RowActions>
              </div>

              {message?.id === x.id && <Notice tone={message.tone} className="mt-3">{message.text}</Notice>}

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
            </li>
          ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

function CancelPanel({ t, onClose, onConfirm }: { t: Text; onClose: () => void; onConfirm: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  return (
    <div className="mt-3 rounded-md bg-[color-mix(in_srgb,var(--red)_10%,transparent)] p-3" role="alertdialog" aria-label={t.appointments.cancelTitle}>
      <p className="font-semibold text-danger">{t.appointments.cancelTitle}</p>
      <p className="mt-1 text-ui text-fg-2">{t.appointments.cancelText}</p>
      <div className="mt-3 flex gap-1.5">
        <Button size="sm" variant="destructive" disabled={busy} onClick={async () => { setBusy(true); await onConfirm(); setBusy(false); }}>{t.appointments.confirmCancel}</Button>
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
    <div className="mt-3 rounded-md border bg-sunken p-3">
      <div className="flex items-center justify-between">
        <p className="font-semibold">{t.appointments.rescheduleTitle}</p>
        <Button size="sm" variant="ghost" onClick={onClose}>{t.common.close}</Button>
      </div>
      {slots === null ? (
        <p className="mt-3 text-fg-3">{t.common.loading}</p>
      ) : (
        <div className="mt-3 space-y-2">
          {[...byDay].map(([day, daySlots]) => (
            <div key={day} className="flex flex-wrap items-center gap-2">
              <span className="w-28 text-ui font-medium text-fg-2">{formatDate(locale, day)}</span>
              {daySlots.map((s) => (
                <Button key={s.start} size="sm" variant="outline" disabled={busy} dir="ltr" className="tabular-nums"
                  onClick={async () => { setBusy(true); await onPick(s.start); setBusy(false); }}>
                  {formatTime(s.start)}
                </Button>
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
    <div className="mt-3 flex flex-col gap-3 rounded-md border bg-sunken p-3">
      <p className="font-semibold">{t.appointments.rateTitle}</p>
      <div className="flex gap-1" role="radiogroup" aria-label={t.appointments.rateTitle} dir="ltr">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" role="radio" aria-checked={stars === n} aria-label={`${n}/5`} onClick={() => setStars(n)}
            className="rounded-sm p-0.5 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/30">
            <StarIcon className={`size-7 transition-colors ${n <= stars ? "fill-warning text-warning" : "fill-surface-3 text-border-strong hover:fill-[color-mix(in_srgb,var(--amber)_35%,transparent)]"}`} />
          </button>
        ))}
      </div>
      <Field label={t.appointments.rateComment}>
        <Textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={2} maxLength={500} />
      </Field>
      <div className="flex gap-1.5">
        <Button size="sm" disabled={stars === 0 || busy} onClick={async () => { setBusy(true); await onSend(stars, comment.trim()); setBusy(false); }}>{t.appointments.sendRating}</Button>
        <Button size="sm" variant="ghost" onClick={onClose}>{t.common.cancel}</Button>
      </div>
    </div>
  );
}

