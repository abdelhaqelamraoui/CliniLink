"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Doctor, Facility, UserAccount } from "@/lib/api/types";
import { PlusIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Notice } from "../common/notice";
import { PageHeader } from "../common/page-header";
import { AddDoctorModal, type AddDoctorText } from "./add-doctor-modal";
import { DoctorsTable } from "./doctors-table";

/** The doctors page: header with "Add a doctor" (administrators), then every doctor. */
export function DoctorsManager({ initial, accounts, facilities, locale, canEdit, t }: {
  initial: Doctor[];
  /** Doctor accounts without a profile yet. */
  accounts: UserAccount[];
  facilities: Facility[];
  locale: Locale;
  canEdit: boolean;
  t: AddDoctorText;
}) {
  const [doctors, setDoctors] = useState(initial);
  const [free, setFree] = useState(accounts);
  const [adding, setAdding] = useState(false);
  const [done, setDone] = useState(false);
  const d = t.doctors;

  function created(doctor: Doctor) {
    setDoctors((prev) => [...prev, doctor]);
    setFree((prev) => prev.filter((a) => a.id !== doctor.id));
    setAdding(false);
    setDone(true);
  }

  return (
    <>
      <PageHeader title={d.title} subtitle={d.subtitle}
        actions={canEdit ? <Button onClick={() => { setDone(false); setAdding(true); }}><PlusIcon />{d.add}</Button> : undefined} />
      {!canEdit && <Notice tone="info">{d.readOnly}</Notice>}
      {done && <Notice tone="success">{d.created}</Notice>}
      <Card className="overflow-hidden">
        {/* Remounts when a doctor is added, so the table shows it. */}
        <DoctorsTable key={doctors.length} initial={doctors} locale={locale} canEdit={canEdit} t={t} />
      </Card>
      {adding && <AddDoctorModal accounts={free} facilities={facilities} t={t} onClose={() => setAdding(false)} onCreated={created} />}
    </>
  );
}
