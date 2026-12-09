"use client";

import { useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { createDoctor, type NewDoctorProfile } from "@/lib/api/doctors";
import type { Doctor, Facility, SpecialtyCode, UserAccount } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { Field } from "../common/field";
import { Modal } from "../common/modal";
import { Notice } from "../common/notice";

export type AddDoctorText = {
  doctors: Dictionary["admin"]["doctors"];
  specialties: Dictionary["specialties"];
  common: Dictionary["common"];
};

const FORM_ID = "add-doctor-form";

/**
 * Creates the public profile of a doctor account (POST /doctors, doctor-availability-service).
 * The account itself comes first, from the Users page (user-auth-service, role DOCTOR); this form
 * lists only the doctor accounts that have no profile yet.
 */
export function AddDoctorModal({ accounts, facilities, t, onClose, onCreated }: {
  accounts: UserAccount[];
  facilities: Facility[];
  t: AddDoctorText;
  onClose: () => void;
  onCreated: (doctor: Doctor) => void;
}) {
  const d = t.doctors;
  const first = accounts[0];
  const [form, setForm] = useState<Omit<NewDoctorProfile, "languages"> & { languages: string }>({
    id: first?.id ?? "",
    firstName: first?.firstName ?? "",
    lastName: first?.lastName ?? "",
    specialty: "general",
    facilityId: facilities[0]?.id ?? "",
    price: 25,
    languages: "fr",
    bio: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));

  function pickAccount(id: string) {
    const account = accounts.find((a) => a.id === id);
    set({ id, firstName: account?.firstName ?? "", lastName: account?.lastName ?? "" });
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const languages = form.languages.split(",").map((l) => l.trim().toLowerCase()).filter(Boolean);
      onCreated(await createDoctor({ ...form, price: Number(form.price), languages }));
    } catch (e) {
      setError(errorMessage(e, t.common.errors));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} title={d.addTitle} description={d.addSubtitle} closeLabel={t.common.close} size="lg"
      footer={(
        <>
          <Button variant="outline" onClick={onClose}>{t.common.cancel}</Button>
          {accounts.length > 0 && <Button type="submit" form={FORM_ID} disabled={busy}>{busy ? d.creating : d.submit}</Button>}
        </>
      )}>
      {accounts.length === 0 ? (
        <Notice tone="info">{d.noAccounts}</Notice>
      ) : (
        <form id={FORM_ID} onSubmit={submit} className="flex flex-col gap-3.5">
          <Field label={d.account}>
            <NativeSelect wrapperClassName="w-full" value={form.id} onChange={(e) => pickAccount(e.target.value)}>
              {accounts.map((a) => (
                <NativeSelectOption key={a.id} value={a.id}>{a.firstName} {a.lastName} · {a.email}</NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid gap-3.5 sm:grid-cols-2">
            <Field label={d.specialty}>
              <NativeSelect wrapperClassName="w-full" value={form.specialty} onChange={(e) => set({ specialty: e.target.value as SpecialtyCode })}>
                {(Object.keys(t.specialties) as SpecialtyCode[]).map((code) => (
                  <NativeSelectOption key={code} value={code}>{t.specialties[code]}</NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field label={d.facility}>
              <NativeSelect wrapperClassName="w-full" required value={form.facilityId} onChange={(e) => set({ facilityId: e.target.value })}>
                {facilities.map((f) => <NativeSelectOption key={f.id} value={f.id}>{f.name}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
            <Field label={`${d.price} (€)`}>
              <Input type="number" required min={0} max={10000} step="0.01" dir="ltr" value={form.price}
                onChange={(e) => set({ price: e.target.value === "" ? 0 : Number(e.target.value) })} />
            </Field>
            <Field label={d.languages} hint={d.languagesHint}>
              <Input dir="ltr" maxLength={60} value={form.languages} onChange={(e) => set({ languages: e.target.value })} />
            </Field>
          </div>
          <Field label={d.bio}>
            <Textarea rows={3} maxLength={2000} value={form.bio} onChange={(e) => set({ bio: e.target.value })} />
          </Field>
          {error && <Notice tone="destructive">{error}</Notice>}
        </form>
      )}
    </Modal>
  );
}
