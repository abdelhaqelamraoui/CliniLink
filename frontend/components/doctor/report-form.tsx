"use client";

import { useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { createReport } from "@/lib/api/reports";
import type { Appointment } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatTime } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Button, Card, CardHeader, Field, Notice, Select, Textarea } from "../ui";
import { ReportIcon } from "../icons";

type Text = { reports: Dictionary["doctor"]["reports"]; common: Dictionary["common"] };

export function ReportForm({ appointments, preselected, session, t }: {
  appointments: Appointment[];
  preselected?: string;
  session: Session;
  t: Text;
}) {
  const [appointmentId, setAppointmentId] = useState(preselected ?? "");
  const [diagnosis, setDiagnosis] = useState("");
  const [prescription, setPrescription] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ tone: "emerald" | "rose"; text: string } | null>(null);
  const r = t.reports;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatus(null);
    try {
      await createReport(session, { appointmentId, diagnosis, prescription, notes });
      setStatus({ tone: "emerald", text: r.written });
      setDiagnosis(""); setPrescription(""); setNotes(""); setAppointmentId("");
    } catch (err) {
      setStatus({ tone: "rose", text: errorMessage(err, t.common.errors) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader title={r.newReport} icon={<ReportIcon className="size-5" />} />
      <form className="space-y-4 p-5" onSubmit={submit}>
        <Field label={r.appointment}>
          <Select required value={appointmentId} onChange={(e) => setAppointmentId(e.target.value)}>
            <option value="" disabled>{r.selectAppointment}</option>
            {appointments.map((a) => <option key={a.id} value={a.id}>{formatTime(a.start)} · {a.patientName}</option>)}
          </Select>
        </Field>
        <Field label={r.diagnosis}><Textarea required value={diagnosis} onChange={(e) => setDiagnosis(e.target.value)} rows={3} /></Field>
        <Field label={r.prescription}><Textarea value={prescription} onChange={(e) => setPrescription(e.target.value)} rows={3} /></Field>
        <Field label={r.notes}><Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} /></Field>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={busy}>{busy ? t.common.saving : r.submit}</Button>
          {status && <Notice tone={status.tone}>{status.text}</Notice>}
        </div>
      </form>
    </Card>
  );
}
