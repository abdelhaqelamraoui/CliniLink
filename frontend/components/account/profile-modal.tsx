"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { Locale } from "@/i18n/config";
import { getMyProfile, updateMyProfile } from "@/lib/api/users";
import type { ProfileInput, UserAccount } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Badge, Button, Field, Input, Notice } from "../ui";
import { Modal } from "../ui/modal";
import { LogOutIcon } from "../icons";

export type ProfileText = {
  profile: Dictionary["profile"];
  accountStatus: Dictionary["accountStatus"];
  roles: Dictionary["roles"];
  common: Dictionary["common"];
};

const FORM_ID = "profile-form";

/**
 * The signed-in user's own profile (user-auth-service /users/me): read it, change the name, phone
 * and date of birth, and sign out of every device. The email cannot be changed.
 * Render it only while it is open: every opening loads the profile again, with a fresh form.
 */
export function ProfileModal({ onClose, session, locale, t }: {
  onClose: () => void;
  session: Session;
  locale: Locale;
  t: ProfileText;
}) {
  const router = useRouter();
  const [account, setAccount] = useState<UserAccount | null>(null);
  const [form, setForm] = useState<ProfileInput>({ firstName: "", lastName: "", phone: "", dateOfBirth: "" });
  // The error itself, translated when shown (so the effect below does not depend on the texts).
  const [loadError, setLoadError] = useState<unknown>(null);
  const [status, setStatus] = useState<{ tone: "emerald" | "rose"; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const p = t.profile;

  // Kept from the first render: after router.refresh() `session` is a new object for the same
  // user, and the profile must not be loaded again (that would reset the form).
  const [stableSession] = useState(session);
  useEffect(() => {
    let cancelled = false;
    getMyProfile(stableSession)
      .then((a) => {
        if (cancelled) return;
        setAccount(a);
        setForm({ firstName: a.firstName, lastName: a.lastName, phone: a.phone ?? "", dateOfBirth: a.dateOfBirth ?? "" });
      })
      .catch((e) => { if (!cancelled) setLoadError(e ?? new Error("load failed")); });
    return () => { cancelled = true; };
  }, [stableSession]);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!account) return;
    setSaving(true);
    setStatus(null);
    try {
      const updated = await updateMyProfile(stableSession, form, account.version);
      setAccount(updated);
      setStatus({ tone: "emerald", text: p.saved });
      router.refresh(); // the menu shows the new name
    } catch (e) {
      setStatus({ tone: "rose", text: errorMessage(e, t.common.errors) });
    } finally {
      setSaving(false);
    }
  }

  const today = new Date().toISOString().slice(0, 10);

  return (
    <Modal open onClose={onClose} title={p.title} description={p.subtitle} closeLabel={t.common.close}
      footer={account && (
        <>
          <form action="/api/auth/logout" method="post" className="me-auto">
            <input type="hidden" name="all_sessions" value="true" />
            <Button type="submit" variant="ghost" size="sm" title={p.signOutEverywhereHint}>
              <LogOutIcon className="size-4 rtl:-scale-x-100" />
              {p.signOutEverywhere}
            </Button>
          </form>
          <Button variant="secondary" onClick={onClose}>{t.common.cancel}</Button>
          <Button type="submit" form={FORM_ID} disabled={saving}>{saving ? t.common.saving : t.common.save}</Button>
        </>
      )}>
      {loadError != null && <Notice tone="rose">{errorMessage(loadError, t.common.errors)}</Notice>}
      {!account && loadError == null && <p className="text-sm text-slate-500">{t.common.loading}</p>}
      {account && (
        <form id={FORM_ID} onSubmit={save} className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="blue">{t.roles[account.role]}</Badge>
            <Badge tone={account.status === "ACTIVE" ? "emerald" : "amber"}>{t.accountStatus[account.status]}</Badge>
            <span className="text-xs text-slate-500">{p.memberSince} {formatDate(locale, account.createdAt.slice(0, 10), "long")}</span>
          </div>
          <Field label={p.email} hint={p.emailHint}>
            <Input value={account.email} readOnly disabled dir="ltr" />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={p.firstName}>
              <Input required maxLength={100} value={form.firstName} autoComplete="given-name"
                onChange={(e) => setForm({ ...form, firstName: e.target.value })} />
            </Field>
            <Field label={p.lastName}>
              <Input required maxLength={100} value={form.lastName} autoComplete="family-name"
                onChange={(e) => setForm({ ...form, lastName: e.target.value })} />
            </Field>
            <Field label={p.phone} hint={p.optional}>
              <Input type="tel" maxLength={32} dir="ltr" value={form.phone ?? ""} autoComplete="tel" placeholder="+33612345678"
                onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            </Field>
            <Field label={p.dateOfBirth} hint={p.optional}>
              <Input type="date" max={today} value={form.dateOfBirth ?? ""} autoComplete="bday"
                onChange={(e) => setForm({ ...form, dateOfBirth: e.target.value })} />
            </Field>
          </div>
          {status && <Notice tone={status.tone}>{status.text}</Notice>}
        </form>
      )}
    </Modal>
  );
}
