"use client";

import { useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { assignableRoles, createUser } from "@/lib/api/users";
import type { NewAccount, UserAccount } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import type { Session } from "@/lib/session";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Field } from "../common/field";
import { Modal } from "../common/modal";
import { Notice } from "../common/notice";

export type CreateUserText = {
  create: Dictionary["admin"]["createUser"];
  users: Dictionary["admin"]["users"];
  roles: Dictionary["roles"];
  common: Dictionary["common"];
};

const FORM_ID = "create-user-form";

/**
 * Creates an account in user-auth-service (POST /admin/users): it creates the Keycloak user with
 * the chosen role and emails the person a link to verify the address and set a password.
 * ADMIN may create doctors and staff; SUPER_ADMIN any role.
 * One Idempotency-Key per form content: pressing "Create" again after a timeout cannot create the
 * account twice, and a corrected form is a new request (a reused key would be refused with 422).
 */
export function CreateUserModal({ session, t, onClose, onCreated }: {
  session: Session;
  t: CreateUserText;
  onClose: () => void;
  onCreated: (account: UserAccount) => void;
}) {
  const roles = assignableRoles(session.user.role);
  const [form, setForm] = useState<NewAccount>({ email: "", firstName: "", lastName: "", role: roles[0] ?? "DOCTOR", phone: "", dateOfBirth: "" });
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<{ account: UserAccount; setupEmailSent: boolean } | null>(null);
  const c = t.create;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await createUser(session, form, idempotencyKey);
      setCreated(result);
      onCreated(result.account);
    } catch (e) {
      setError(errorMessage(e, t.common.errors));
    } finally {
      setBusy(false);
    }
  }

  const set = (patch: Partial<NewAccount>) => {
    setForm({ ...form, ...patch });
    setIdempotencyKey(crypto.randomUUID());
  };

  return (
    <Modal open onClose={onClose} title={c.title} description={c.subtitle} closeLabel={t.common.close}
      footer={created ? (
        <Button onClick={onClose}>{t.common.close}</Button>
      ) : (
        <>
          <Button variant="outline" onClick={onClose}>{t.common.cancel}</Button>
          <Button type="submit" form={FORM_ID} disabled={busy}>{busy ? c.creating : c.submit}</Button>
        </>
      )}>
      {created ? (
        <div className="flex flex-col gap-3">
          <Notice tone="success" title={c.done}>
            {created.account.firstName} {created.account.lastName} · <span dir="ltr">{created.account.email}</span> · {t.roles[created.account.role]}
          </Notice>
          <Notice tone={created.setupEmailSent ? "info" : "warning"}>{created.setupEmailSent ? c.emailSent : c.emailNotSent}</Notice>
        </div>
      ) : (
        <form id={FORM_ID} onSubmit={submit} className="flex flex-col gap-3.5">
          <Field label={t.users.email}>
            <Input type="email" required maxLength={254} dir="ltr" autoComplete="off" value={form.email}
              onChange={(e) => set({ email: e.target.value })} />
          </Field>
          <div className="grid gap-3.5 sm:grid-cols-2">
            <Field label={c.firstName}>
              <Input required maxLength={100} autoComplete="off" value={form.firstName} onChange={(e) => set({ firstName: e.target.value })} />
            </Field>
            <Field label={c.lastName}>
              <Input required maxLength={100} autoComplete="off" value={form.lastName} onChange={(e) => set({ lastName: e.target.value })} />
            </Field>
            <Field label={t.users.role} hint={session.user.role === "SUPER_ADMIN" ? undefined : c.adminLimits}>
              <NativeSelect wrapperClassName="w-full" value={form.role} onChange={(e) => set({ role: e.target.value as NewAccount["role"] })}>
                {roles.map((r) => <NativeSelectOption key={r} value={r}>{t.roles[r]}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
            <Field label={t.users.phone} hint={c.optional}>
              <Input type="tel" maxLength={32} dir="ltr" autoComplete="off" value={form.phone ?? ""} onChange={(e) => set({ phone: e.target.value })} />
            </Field>
            <Field label={t.users.dateOfBirth} hint={c.optional}>
              <Input type="date" max={new Date().toISOString().slice(0, 10)} value={form.dateOfBirth ?? ""} onChange={(e) => set({ dateOfBirth: e.target.value })} />
            </Field>
          </div>
          <p className="text-xs text-fg-3">{c.emailExplained}</p>
          {error && <Notice tone="destructive">{error}</Notice>}
        </form>
      )}
    </Modal>
  );
}
