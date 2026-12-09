"use client";

import { useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { Locale } from "@/i18n/config";
import { assignableRoles, canManageAccount, changeRole, setAccountActive } from "@/lib/api/users";
import type { Role, UserAccount } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Modal } from "../common/modal";
import { Notice } from "../common/notice";
import { accountTone } from "../common/status";

export type UsersText = {
  users: Dictionary["admin"]["users"];
  roles: Dictionary["roles"];
  accountStatus: Dictionary["accountStatus"];
  common: Dictionary["common"];
};

/**
 * One account (user-auth-service /admin/users/{id}): its details, and the actions the signed-in
 * administrator may take on it: change its role (PUT /admin/users/{id}/roles, with the version last
 * read), deactivate it (after a confirmation) or reactivate it.
 */
export function UserDetailsModal({ account, session, locale, t, onClose, onChanged, onAssign }: {
  account: UserAccount;
  session: Session;
  locale: Locale;
  t: UsersText;
  onClose: () => void;
  /** The account after a change, to update the list. */
  onChanged: (account: UserAccount) => void;
  /** Opens the staff assignments of a STAFF account. */
  onAssign: (account: UserAccount) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [role, setRole] = useState<Role>(account.role);
  const [roleSaved, setRoleSaved] = useState(false);
  const u = t.users;
  const isSelf = account.id === session.user.id;
  const manageable = !isSelf && canManageAccount(session.user.role, account.role);
  const active = account.status !== "DEACTIVATED";
  // The current role stays in the list even when the actor could not give it.
  const roleChoices = [...new Set<Role>([account.role, ...assignableRoles(session.user.role)])];

  async function saveRole() {
    setBusy(true);
    setError(null);
    setRoleSaved(false);
    try {
      const updated = await changeRole(session, account.id, role, account.version);
      onChanged(updated);
      setRoleSaved(true);
    } catch (e) {
      setError(errorMessage(e, t.common.errors));
    } finally {
      setBusy(false);
    }
  }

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
    [u.id, <code key="id" className="font-mono text-xs break-all text-fg-3" dir="ltr">{account.id}</code>],
  ];

  return (
    <Modal open onClose={onClose} title={`${account.firstName} ${account.lastName}`} closeLabel={t.common.close}
      footer={
        <>
          {account.role === "STAFF" && manageable && (
            <Button variant="outline" className="me-auto" onClick={() => onAssign(account)}>{u.assignments}</Button>
          )}
          {manageable && !confirming && (
            <Button variant={active ? "ghost-destructive" : "outline"} onClick={() => (active ? setConfirming(true) : toggle())} disabled={busy}>
              {active ? u.deactivate : u.reactivate}
            </Button>
          )}
          <Button variant="outline" onClick={onClose}>{t.common.close}</Button>
        </>
      }>
      <div className="flex flex-col gap-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="accent">{t.roles[account.role]}</Badge>
          <Badge variant={accountTone[account.status]}>{t.accountStatus[account.status]}</Badge>
          {isSelf && <Badge variant="outline">{u.you}</Badge>}
        </div>
        <dl className="divide-y divide-divider rounded-md border">
          {rows.map(([label, value]) => (
            <div key={label} className="grid grid-cols-3 gap-3 px-3 py-2">
              <dt className="text-fg-3">{label}</dt>
              <dd className="col-span-2">{value}</dd>
            </div>
          ))}
        </dl>
        {manageable && (
          <div className="rounded-md border bg-sunken p-3">
            <label htmlFor="user-role" className="text-ui font-medium">{u.changeRole}</label>
            <div className="mt-2 flex flex-wrap gap-2">
              <NativeSelect id="user-role" wrapperClassName="flex-1" value={role}
                onChange={(e) => { setRole(e.target.value as Role); setRoleSaved(false); }}>
                {roleChoices.map((r) => <NativeSelectOption key={r} value={r}>{t.roles[r]}</NativeSelectOption>)}
              </NativeSelect>
              <Button variant="outline" onClick={saveRole} disabled={busy || role === account.role}>{u.saveRole}</Button>
            </div>
            <p className="mt-2 text-xs text-fg-3">{roleSaved ? u.roleSaved : u.roleHint}</p>
          </div>
        )}
        {account.status === "PENDING" && <Notice tone="warning">{u.pendingHint}</Notice>}
        {!manageable && !isSelf && <p className="text-xs text-fg-3">{u.cannotManage}</p>}
        {confirming && (
          <div role="alertdialog" aria-label={u.deactivateTitle} className="rounded-md bg-[color-mix(in_srgb,var(--red)_10%,transparent)] p-3">
            <p className="font-semibold text-danger">{u.deactivateTitle}</p>
            <p className="mt-1 text-ui text-fg-2">{u.deactivateText}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="destructive" size="sm" onClick={toggle} disabled={busy}>{u.deactivate}</Button>
              <Button variant="ghost" size="sm" onClick={() => setConfirming(false)} disabled={busy}>{t.common.cancel}</Button>
            </div>
          </div>
        )}
        {error && <Notice tone="destructive">{error}</Notice>}
      </div>
    </Modal>
  );
}
