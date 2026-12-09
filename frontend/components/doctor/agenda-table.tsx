"use client";

import Link from "next/link";
import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { checkIn, completeAppointment, markNoShow } from "@/lib/api/appointments";
import type { Appointment } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatTime } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Badge, Button, Notice, Table, td, th } from "../ui";
import { statusTone } from "../patient/appointment-summary";

type Text = { today: Dictionary["doctor"]["today"]; appointmentStatus: Dictionary["appointmentStatus"]; errors: Dictionary["common"]["errors"] };

export function AgendaTable({ initial, session, locale, t }: { initial: Appointment[]; session: Session; locale: Locale; t: Text }) {
  const [items, setItems] = useState(initial);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const d = t.today;

  async function act(id: string, action: typeof checkIn) {
    setBusy(id);
    setError(null);
    try {
      const updated = await action(session, id);
      setItems((prev) => prev.map((a) => (a.id === id ? updated : a)));
    } catch (e) {
      setError(errorMessage(e, t.errors));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      {error && <div className="px-5 pt-4"><Notice tone="rose">{error}</Notice></div>}
      <Table>
        <thead className="border-b border-slate-100 bg-slate-50/60">
          <tr><th className={th}>{d.time}</th><th className={th}>{d.patient}</th><th className={th}>{d.reason}</th><th className={th}>{d.status}</th><th className={th}><span className="sr-only">Actions</span></th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((a) => (
            <tr key={a.id} className={a.status === "CANCELLED" ? "opacity-50" : undefined}>
              <td className={`${td} font-semibold tabular-nums text-slate-900`} dir="ltr">{formatTime(a.start)}</td>
              <td className={`${td} font-medium text-slate-900`}>{a.patientName}</td>
              <td className={td}>{a.reason}</td>
              <td className={td}><Badge tone={statusTone[a.status]}>{t.appointmentStatus[a.status]}</Badge></td>
              <td className={`${td} text-end`}>
                <div className="flex justify-end gap-2">
                  {a.status === "CONFIRMED" && (
                    <>
                      <Button size="sm" variant="secondary" disabled={busy === a.id} onClick={() => act(a.id, checkIn)}>{d.checkIn}</Button>
                      <Button size="sm" variant="ghost" disabled={busy === a.id} onClick={() => act(a.id, markNoShow)}>{d.noShow}</Button>
                    </>
                  )}
                  {a.status === "CHECKED_IN" && (
                    <Button size="sm" variant="secondary" disabled={busy === a.id} onClick={() => act(a.id, completeAppointment)}>{d.complete}</Button>
                  )}
                  {a.status === "COMPLETED" && !a.hasReport && (
                    <Link href={`/${locale}/doctor/reports?appointment=${a.id}`} className="rounded-full px-3 py-1.5 text-sm font-semibold text-teal-700 hover:bg-teal-50">{d.writeReport}</Link>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );
}
