"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { setDoctorActive } from "@/lib/api/doctors";
import type { Doctor } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatPrice, formatRating, initials } from "@/lib/format";
import { Avatar, Badge, Button, Notice, Table, td, th } from "../ui";

type Text = { doctors: Dictionary["admin"]["doctors"]; specialties: Dictionary["specialties"]; errors: Dictionary["common"]["errors"] };

export function DoctorsTable({ initial, locale, t }: { initial: Doctor[]; locale: Locale; t: Text }) {
  const [items, setItems] = useState(initial);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const d = t.doctors;

  async function toggle(doc: Doctor) {
    setBusy(doc.id);
    setError(null);
    try {
      const updated = await setDoctorActive(doc.id, !doc.active);
      setItems((prev) => prev.map((x) => (x.id === doc.id ? updated : x)));
    } catch (e) {
      setError(errorMessage(e, t.errors));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      {error && <div className="p-4"><Notice tone="rose">{error}</Notice></div>}
      <Table>
        <thead className="border-b border-slate-100 bg-slate-50/60">
          <tr><th className={th}>{d.name}</th><th className={th}>{d.specialty}</th><th className={th}>{d.facility}</th><th className={th}>{d.price}</th><th className={th}>{d.rating}</th><th className={th}>{d.status}</th><th className={th}><span className="sr-only">Actions</span></th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((doc) => {
            const name = `Dr. ${doc.firstName} ${doc.lastName}`;
            return (
              <tr key={doc.id}>
                <td className={td}><span className="flex items-center gap-3"><Avatar initials={initials(name)} className="size-8 text-xs" /><span className="font-medium text-slate-900">{name}</span></span></td>
                <td className={td}>{t.specialties[doc.specialty]}</td>
                <td className={td}>{doc.facilityName}</td>
                <td className={`${td} tabular-nums`}>{formatPrice(locale, doc.price)}</td>
                <td className={`${td} tabular-nums`}>★ {formatRating(locale, doc.rating)}</td>
                <td className={td}><Badge tone={doc.active ? "emerald" : "slate"}>{doc.active ? d.active : d.inactive}</Badge></td>
                <td className={`${td} text-end`}>
                  <Button size="sm" variant={doc.active ? "ghost" : "secondary"} disabled={busy === doc.id} onClick={() => toggle(doc)}>
                    {doc.active ? d.deactivate : d.activate}
                  </Button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </Table>
    </>
  );
}
