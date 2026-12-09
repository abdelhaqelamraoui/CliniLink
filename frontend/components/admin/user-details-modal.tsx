"use client";

import { useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { Locale } from "@/i18n/config";
import { canManageAccount, setAccountActive } from "@/lib/api/users";
import type { UserAccount } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Badge, Button, Notice } from "../ui";
import { Modal } from "../ui/modal";

export type UsersText = {
  users: Dictionary["admin"]["users"];
  roles: Dictionary["roles"];
  accountStatus: Dictionary["accountStatus"];
  common: Dictionary["common"];
};

export const statusTone = { ACTIVE: "emerald", PENDING: "amber", DEACTIVATED: "slate" } as const;

/**
 * One account (user-auth-service /admin/users/{id}): its details, and the actions the signed-in
 * administrator may take on it. Deactivation asks for a confirmation first.
 * `extraActions` adds buttons for the other modals (role change, staff assignments).
 */
export function UserDetailsModal({ account, session, locale, t, onClose, onChanged, extraActions }: {
  account: UserAccount;
  session: Session;
  locale: Locale;
  t: UsersText;
  onClose: () => void;
  /** The account after a change, to update the list. */
  onChanged: (account: UserAccount) => void;
  extraActions?: React.ReactNode;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const u = t.users;
  const isSelf = account.id === session.user.id;
  const manageable = !isSelf && canManageAccount(session.user.role, account.role);
  const active = account.status !== "DEACTIVATED";

  async function toggle() {
    setBusy(true);
    setError(null);
    try {
      onChanged(await setAccountActive(session, account.id, !active));
      setConfirming(false);
    } catch (e) {
      setError(errorMessage(e, t.common.errors));
    } finally {
      setBusy(false);
    }
  }

  const rows: [string, React.ReactNode][] = [
    [u.email, <span key="email" dir="ltr">{account.email}</span>],
    [u.phone, account.phone ? <span key="phone" dir="ltr">{account.phone}</span> : "—"],
    [u.dateOfBirth, account.dateOfBirth ? formatDate(locale, account.dateOfBirth, "long") : "—"],
    [u.created, formatDate(locale, account.createdAt.slice(0, 10), "long")],
    [u.updated, formatDate(locale, account.updatedAt.slice(0, 10), "long")],
    [u.id, <code key="id" className="break-all text-xs text-slate-500" dir="ltr">{account.id}</code>],
  ];

  return (
    <Modal open onClose={onClose} title={`${account.firstName} ${account.lastName}`} closeLabel={t.common.close}
      footer={
        <>
          {extraActions}
          {manageable && !confirming && (
            <Button variant={active ? "danger" : "secondary"} onClick={() => (active ? setConfirming(true) : toggle())} disabled={busy}>
              {active ? u.deactivate : u.reactivate}
            </Button>
          )}
          <Button variant="secondary" onClick={onClose}>{t.common.close}</Button>
        </>
      }>
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="blue">{t.roles[account.role]}</Badge>
          <Badge tone={statusTone[account.status]}>{t.accountStatus[account.status]}</Badge>
          {isSelf && <Badge tone="teal">{u.you}</Badge>}
        </div>
        <dl className="divide-y divide-slate-100 rounded-2xl border border-slate-200 text-sm">
          {rows.map(([label, value]) => (
            <div key={label} className="grid grid-cols-3 gap-3 px-4 py-2.5">
              <dt className="text-slate-500">{label}</dt>
              <dd className="col-span-2 text-slate-900">{value}</dd>
            </div>
          ))}
        </dl>
        {account.status === "PENDING" && <Notice tone="amber">{u.pendingHint}</Notice>}
        {!manageable && !isSelf && <p className="text-xs text-slate-500">{u.cannotManage}</p>}
        {confirming && (
          <div role="alertdialog" aria-label={u.deactivateTitle} className="rounded-2xl border border-rose-200 bg-rose-50 p-4">
            <p className="font-semibold text-rose-900">{u.deactivateTitle}</p>
            <p className="mt-1 text-sm text-rose-900/80">{u.deactivateText}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="danger" size="sm" onClick={toggle} disabled={busy}>{u.deactivate}</Button>
              <Button variant="ghost" size="sm" onClick={() => setConfirming(false)} disabled={busy}>{t.common.cancel}</Button>
            </div>
          </div>
        )}
        {error && <Notice tone="rose">{error}</Notice>}
      </div>
    </Modal>
  );
}
