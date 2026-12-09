"use client";

import { useMemo, useRef, useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { bookAppointment, findBooking } from "@/lib/api/appointments";
import type { Appointment, BookingRequest, Doctor, Slot } from "@/lib/api/types";
import { errorCode, errorMessage } from "@/lib/errors";
import { formatDate, formatPrice, formatTime } from "@/lib/format";
import type { Session } from "@/lib/session";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { Field } from "../common/field";
import { Notice } from "../common/notice";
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
      <Card className="items-center px-6 py-10 text-center">
        <span className="grid size-12 place-items-center rounded-full bg-[color-mix(in_srgb,var(--green)_12%,transparent)] text-success"><CheckIcon className="size-6" /></span>
        <h2 className="mt-4 text-lg font-semibold">{d.bookedTitle}</h2>
        <p className="mt-1 font-medium">
          {formatDate(locale, a.start, "long")} · <span dir="ltr" className="tabular-nums">{formatTime(a.start)}</span>
        </p>
        <p className="mt-1.5 max-w-sm text-ui text-fg-2">{d.bookedText}</p>
        <Button asChild className="mt-5"><Link href={`/${locale}/patient/appointments`}>{d.viewAppointments}</Link></Button>
      </Card>
    );
  }

  const busy = state.kind === "booking" || state.kind === "checking";

  return (
    <Card>
      <CardHeader><CalendarIcon /><CardTitle>{d.chooseSlot}</CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1" role="tablist">
          {days.map((iso) => (
            <Button
              key={iso}
              role="tab"
              aria-selected={iso === day}
              variant={iso === day ? "default" : "outline"}
              className="shrink-0"
              onClick={() => { setDay(iso); setSelected(null); }}
            >
              {formatDate(locale, iso)}
            </Button>
          ))}
        </div>

        {daySlots.some((s) => s.available) ? (
          <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-5" dir="ltr">
            {daySlots.map((s) => {
              const free = s.available && !taken.has(s.start);
              return (
                <Button
                  key={s.start}
                  variant="outline"
                  disabled={!free || busy}
                  aria-pressed={selected === s.start}
                  onClick={() => choose(s.start)}
                  className={cn(
                    "tabular-nums",
                    selected === s.start && "border-primary bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] text-primary ring-[3px] ring-ring/15 hover:bg-[color-mix(in_srgb,var(--primary)_14%,transparent)]",
                    !free && "bg-surface-2 text-fg-4 line-through",
                  )}
                >
                  {formatTime(s.start)}
                </Button>
              );
            })}
          </div>
        ) : (
          <p className="text-fg-3">{d.noSlots}</p>
        )}

        {state.kind === "taken" && <Notice tone="warning" title={d.takenTitle}>{t.common.errors.SLOT_TAKEN}</Notice>}
        {state.kind === "notFound" && <Notice tone="info">{d.notFound}</Notice>}
        {state.kind === "error" && <Notice tone="destructive">{state.message}</Notice>}
        {(state.kind === "timeout" || state.kind === "checking") && (
          <div className="rounded-md bg-[color-mix(in_srgb,var(--amber)_12%,transparent)] p-3 text-ui" role="status">
            <p className="flex items-center gap-2 font-semibold"><AlertIcon className="size-4 text-warning" />{d.timeoutTitle}</p>
            <p className="mt-1 text-fg-2">{d.timeoutText}</p>
            <Button size="sm" className="mt-3" onClick={checkStatus} disabled={state.kind === "checking"}>
              {state.kind === "checking" ? d.checking : d.checkStatus}
            </Button>
          </div>
        )}

        {selected && state.kind !== "timeout" && state.kind !== "checking" && (
          <div className="flex flex-col gap-3.5 border-t pt-4">
            <div className="flex items-center justify-between rounded-md border bg-sunken px-3 py-2.5">
              <div>
                <p className="text-xs text-fg-3">{d.summary}</p>
                <p className="font-medium">
                  {formatDate(locale, selected, "long")} · <span dir="ltr" className="tabular-nums">{formatTime(selected)}</span>
                </p>
              </div>
              <p className="text-lg font-semibold tabular-nums">{formatPrice(locale, doctor.price)}</p>
            </div>
            <Field label={d.reason}>
              <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder={d.reasonPlaceholder} maxLength={200} rows={2} />
            </Field>
            <Button size="lg" className="w-full" onClick={book} disabled={busy}>
              {state.kind === "booking" ? d.booking : d.confirm}
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
