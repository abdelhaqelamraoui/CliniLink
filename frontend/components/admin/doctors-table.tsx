"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { setDoctorActive } from "@/lib/api/doctors";
import type { Doctor } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatPrice, formatRating, initials } from "@/lib/format";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ConfirmDialog } from "../common/confirm-dialog";
import { Notice } from "../common/notice";
import { IconAction, RowActions } from "../common/row-actions";
import { PersonAvatar } from "../common/person-avatar";
import { EyeIcon, EyeOffIcon, MonitorIcon, StarIcon } from "../icons";

type Text = { doctors: Dictionary["admin"]["doctors"]; specialties: Dictionary["specialties"]; common: Dictionary["common"] };

/** Every doctor, listed or hidden. Administrators show and hide them in the patients' search. */
export function DoctorsTable({ initial, locale, canEdit, t }: { initial: Doctor[]; locale: Locale; canEdit: boolean; t: Text }) {
  const [items, setItems] = useState(initial);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hiding, setHiding] = useState<Doctor | null>(null);
  const d = t.doctors;

  async function toggle(doc: Doctor) {
    setBusy(doc.id);
    setError(null);
    try {
      const updated = await setDoctorActive(doc.id, !doc.active);
      setItems((prev) => prev.map((x) => (x.id === doc.id ? updated : x)));
      setHiding(null);
    } catch (e) {
      setError(errorMessage(e, t.common.errors));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      {error && <div className="p-4 pb-0"><Notice tone="destructive">{error}</Notice></div>}
      <Table className="min-w-[44rem]">
        <TableHeader>
          <TableRow>
            <TableHead>{d.name}</TableHead><TableHead>{d.specialty}</TableHead><TableHead>{d.facility}</TableHead>
            <TableHead>{d.price}</TableHead><TableHead>{d.rating}</TableHead><TableHead>{d.status}</TableHead>
            <TableHead className="text-end">{t.common.actions}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {items.map((doc) => {
            const name = `Dr. ${doc.firstName} ${doc.lastName}`;
            return (
              <TableRow key={doc.id}>
                <TableCell><span className="flex items-center gap-2.5"><PersonAvatar initials={initials(name)} size="sm" /><span className="font-medium">{name}</span></span></TableCell>
                <TableCell className="text-fg-2">{t.specialties[doc.specialty]}</TableCell>
                <TableCell className="text-fg-2">{doc.facilityName}</TableCell>
                <TableCell className="tabular-nums">{formatPrice(locale, doc.price)}</TableCell>
                <TableCell className="tabular-nums"><span className="inline-flex items-center gap-1"><StarIcon className="size-3.5 fill-warning text-warning" />{formatRating(locale, doc.rating)}</span></TableCell>
                <TableCell><Badge variant={doc.active ? "green" : "default"}>{doc.active ? d.active : d.inactive}</Badge></TableCell>
                <TableCell>
                  <RowActions>
                    <IconAction label={d.screen} icon={<MonitorIcon />} href={`/${locale}/screen/doctors/${doc.id}`} external />
                    {canEdit && (doc.active
                      ? <IconAction label={d.hide} icon={<EyeOffIcon />} tone="danger" disabled={busy === doc.id} onClick={() => setHiding(doc)} />
                      : <IconAction label={d.show} icon={<EyeIcon />} tone="success" disabled={busy === doc.id} onClick={() => toggle(doc)} />)}
                  </RowActions>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      {hiding && (
        <ConfirmDialog title={d.hideTitle} text={<><strong className="text-foreground">Dr. {hiding.firstName} {hiding.lastName}</strong> · {d.hideText}</>}
          confirmLabel={d.hide} cancelLabel={t.common.cancel} closeLabel={t.common.close} busy={busy === hiding.id}
          onConfirm={() => toggle(hiding)} onClose={() => setHiding(null)} />
      )}
    </>
  );
}
