"use client";

import { useMemo, useRef, useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { bookAppointment, findBooking } from "@/lib/api/appointments";
import type { Appointment, BookingRequest, Doctor, Slot } from "@/lib/api/types";
import { errorCode, errorMessage } from "@/lib/errors";
import { formatDate, formatPrice, formatTime } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Button, ButtonLink, Card, CardHeader, Field, Notice, Textarea } from "../ui";
import { AlertIcon, CalendarIcon, CheckIcon } from "../icons";

type Text = { doctor: Dictionary["patient"]["doctor"]; common: Dictionary["common"] };

type State =
  | { kind: "idle" }
  | { kind: "booking" }
  | { kind: "confirmed"; appointment: Appointment }
  | { kind: "taken" }
  | { kind: "timeout" }
  | { kind: "checking" }
  | { kind: "notFound" }
  | { kind: "error"; message: string };

/** Pick a day and a free slot, then book. Handles the three outcomes: confirmed, taken, unknown. */
export function BookingPanel({ doctor, slots, session, locale, t }: {
  doctor: Doctor;
  slots: Slot[];
  session: Session;
  locale: Locale;
  t: Text;
}) {
  const [taken, setTaken] = useState<Set<string>>(new Set());
  const days = useMemo(() => [...new Set(slots.map((s) => s.start.slice(0, 10)))], [slots]);
  const [day, setDay] = useState(days[0]);
  const [selected, setSelected] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });
  // One key per booking attempt: a retry or a status check after a timeout reuses it.
  const idempotencyKey = useRef<string>("");
  const d = t.doctor;

  const daySlots = slots.filter((s) => s.start.startsWith(day));
  const request = (): BookingRequest => ({ doctorId: doctor.id, start: selected!, reason: reason.trim() || undefined });

  function choose(start: string) {
    setSelected(start);
    setState({ kind: "idle" });
    idempotencyKey.current = crypto.randomUUID();
  }

  async function book() {
    if (!selected) return;
    setState({ kind: "booking" });
    try {
      setState({ kind: "confirmed", appointment: await bookAppointment(session, request(), idempotencyKey.current) });
    } catch (e) {
      const code = errorCode(e);
      if (code === "SLOT_TAKEN") {
        setTaken((prev) => new Set(prev).add(selected));
        setSelected(null);
        setState({ kind: "taken" });
      } else if (code === "TIMEOUT") {
        setState({ kind: "timeout" });
      } else {
        setState({ kind: "error", message: errorMessage(e, t.common.errors) });
      }
    }
  }

  async function checkStatus() {
    setState({ kind: "checking" });
    try {
      const found = await findBooking(session, request(), idempotencyKey.current);
      setState(found ? { kind: "confirmed", appointment: found } : { kind: "notFound" });
    } catch (e) {
      setState({ kind: "error", message: errorMessage(e, t.common.errors) });
    }
  }

  if (state.kind === "confirmed") {
    const a = state.appointment;
    return (
      <Card className="p-6 text-center">
        <span className="mx-auto grid size-14 place-items-center rounded-full bg-emerald-100 text-emerald-700"><CheckIcon className="size-7" /></span>
        <h2 className="mt-4 text-xl font-semibold text-slate-900">{d.bookedTitle}</h2>
        <p className="mt-1 font-medium text-slate-800">
          {formatDate(locale, a.start, "long")} · <span dir="ltr">{formatTime(a.start)}</span>
        </p>
        <p className="mt-2 text-sm text-slate-600">{d.bookedText}</p>
        <ButtonLink href={`/${locale}/patient/appointments`} className="mt-5">{d.viewAppointments}</ButtonLink>
      </Card>
    );
  }

  const busy = state.kind === "booking" || state.kind === "checking";

  return (
    <Card>
      <CardHeader title={d.chooseSlot} icon={<CalendarIcon className="size-5" />} />
      <div className="space-y-5 p-5">
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1" role="tablist">
          {days.map((iso) => (
            <button
              key={iso}
              type="button"
              role="tab"
              aria-selected={iso === day}
              onClick={() => { setDay(iso); setSelected(null); }}
              className={`shrink-0 rounded-xl border px-3 py-2 text-center text-sm transition ${
                iso === day ? "border-teal-600 bg-teal-600 text-white" : "border-slate-200 text-slate-700 hover:border-teal-300"
              }`}
            >
              {formatDate(locale, iso)}
            </button>
          ))}
        </div>

        {daySlots.some((s) => s.available) ? (
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-4" dir="ltr">
            {daySlots.map((s) => {
              const free = s.available && !taken.has(s.start);
              return (
                <button
                  key={s.start}
                  type="button"
                  disabled={!free || busy}
                  aria-pressed={selected === s.start}
                  onClick={() => choose(s.start)}
                  className={`rounded-lg border px-2 py-2 text-sm font-medium tabular-nums transition disabled:cursor-not-allowed ${
                    selected === s.start
                      ? "border-teal-600 bg-teal-50 text-teal-800 ring-2 ring-teal-600/20"
                      : free
                        ? "border-slate-200 text-slate-800 hover:border-teal-400"
                        : "border-slate-100 bg-slate-50 text-slate-300 line-through"
                  }`}
                >
                  {formatTime(s.start)}
                </button>
              );
            })}
          </div>
        ) : (
          <p className="text-sm text-slate-500">{d.noSlots}</p>
        )}

        {state.kind === "taken" && <Notice tone="amber" title={d.takenTitle}>{t.common.errors.SLOT_TAKEN}</Notice>}
        {state.kind === "notFound" && <Notice tone="sky">{d.notFound}</Notice>}
        {state.kind === "error" && <Notice tone="rose">{state.message}</Notice>}
        {(state.kind === "timeout" || state.kind === "checking") && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900" role="status">
            <p className="flex items-center gap-2 font-semibold"><AlertIcon className="size-4" />{d.timeoutTitle}</p>
            <p className="mt-1">{d.timeoutText}</p>
            <Button size="sm" className="mt-3" onClick={checkStatus} disabled={state.kind === "checking"}>
              {state.kind === "checking" ? d.checking : d.checkStatus}
            </Button>
          </div>
        )}

        {selected && state.kind !== "timeout" && state.kind !== "checking" && (
          <div className="space-y-4 border-t border-slate-100 pt-5">
            <div className="flex items-center justify-between rounded-xl bg-slate-50 px-4 py-3">
              <div>
                <p className="text-xs text-slate-500">{d.summary}</p>
                <p className="font-semibold text-slate-900">
                  {formatDate(locale, selected, "long")} · <span dir="ltr">{formatTime(selected)}</span>
                </p>
              </div>
              <p className="text-lg font-bold text-slate-900">{formatPrice(locale, doctor.price)}</p>
            </div>
            <Field label={d.reason}>
              <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder={d.reasonPlaceholder} maxLength={200} rows={2} />
            </Field>
            <Button size="lg" className="w-full" onClick={book} disabled={busy}>
              {state.kind === "booking" ? d.booking : d.confirm}
            </Button>
          </div>
        )}
      </div>
    </Card>
  );
}

