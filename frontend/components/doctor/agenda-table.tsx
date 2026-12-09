"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { checkIn, completeAppointment, markNoShow } from "@/lib/api/appointments";
import type { Appointment } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatTime } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Notice } from "../common/notice";
import { IconAction, RowActions } from "../common/row-actions";
import { CheckIcon, EditIcon, UserCheckIcon, UserXIcon } from "../icons";
import { appointmentTone } from "../common/status";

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
      {error && <div className="px-4 pt-4"><Notice tone="destructive">{error}</Notice></div>}
      <Table className="min-w-[40rem]">
        <TableHeader>
          <TableRow><TableHead>{d.time}</TableHead><TableHead>{d.patient}</TableHead><TableHead>{d.reason}</TableHead><TableHead>{d.status}</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow>
        </TableHeader>
        <TableBody>
          {items.map((a) => (
            <TableRow key={a.id} className={a.status === "CANCELLED" ? "opacity-50" : undefined}>
              <TableCell className="font-medium tabular-nums" dir="ltr">{formatTime(a.start)}</TableCell>
              <TableCell className="font-medium">{a.patientName}</TableCell>
              <TableCell className="text-fg-2">{a.reason}</TableCell>
              <TableCell><Badge variant={appointmentTone[a.status]}>{t.appointmentStatus[a.status]}</Badge></TableCell>
              <TableCell>
                <RowActions>
                  {a.status === "CONFIRMED" && (
                    <>
                      <IconAction label={d.checkIn} icon={<UserCheckIcon />} tone="success" disabled={busy === a.id} onClick={() => act(a.id, checkIn)} />
                      <IconAction label={d.noShow} icon={<UserXIcon />} tone="warning" disabled={busy === a.id} onClick={() => act(a.id, markNoShow)} />
                    </>
                  )}
                  {a.status === "CHECKED_IN" && (
                    <IconAction label={d.complete} icon={<CheckIcon />} tone="success" disabled={busy === a.id} onClick={() => act(a.id, completeAppointment)} />
                  )}
                  {a.status === "COMPLETED" && !a.hasReport && (
                    <IconAction label={d.writeReport} icon={<EditIcon />} tone="primary" href={`/${locale}/doctor/reports?appointment=${a.id}`} />
                  )}
                </RowActions>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </>
  );
}
