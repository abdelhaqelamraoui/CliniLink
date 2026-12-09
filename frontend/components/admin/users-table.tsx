"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import { ACCOUNT_STATUSES, ALL_ROLES, assignableRoles, canManageAccount, searchUsers, setAccountActive } from "@/lib/api/users";
import type { AccountStatus, Role, UserAccount, UserPage, UserSearch } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { fill } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState } from "../common/empty-state";
import { ConfirmDialog } from "../common/confirm-dialog";
import { Notice } from "../common/notice";
import { IconAction, RowActions } from "../common/row-actions";
import { accountTone } from "../common/status";
import { EyeIcon, LinkIcon, PlusIcon, SearchIcon, UserCheckIcon, UserCogIcon, UserXIcon, UsersIcon } from "../icons";
import { CreateUserModal, type CreateUserText } from "./create-user-modal";
import { StaffAssignmentsModal, type AssignmentsText } from "./staff-assignments-modal";
import { UserDetailsModal, type UsersText } from "./user-details-modal";

/**
 * Every account of user-auth-service (/admin/users), for ADMIN and SUPER_ADMIN: search by name or
 * email, filter by role and status, page through the results. A row opens the account's modal.
 */
export function UsersTable({ initial, initialRole, session, locale, t }: {
  initial: UserPage;
  /** Role filter the page was opened with (?role=, from the roles page). */
  initialRole?: Role;
  session: Session;
  locale: Locale;
  t: UsersText & { create: CreateUserText["create"]; assignments: AssignmentsText["assignments"] };
}) {
  const [page, setPage] = useState(initial);
  const [filters, setFilters] = useState<UserSearch>({ q: "", role: initialRole, status: undefined });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<UserAccount | null>(null);
  const [creating, setCreating] = useState(false);
  const [assigning, setAssigning] = useState<UserAccount | null>(null);
  const [deactivating, setDeactivating] = useState<UserAccount | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const u = t.users;

  /** Deactivates (after the confirmation) or reactivates an account from its row. */
  async function setActive(account: UserAccount, active: boolean) {
    setBusy(account.id);
    setError(null);
    try {
      const changed = await setAccountActive(session, account.id, active);
      setPage((p) => ({ ...p, items: p.items.map((x) => (x.id === changed.id ? changed : x)) }));
      setDeactivating(null);
    } catch (e) {
      setError(errorMessage(e, t.common.errors));
      setDeactivating(null);
    } finally {
      setBusy(null);
    }
  }

  async function load(search: UserSearch) {
    setLoading(true);
    setError(null);
    try {
      setPage(await searchUsers(session, search));
    } catch (e) {
      setError(errorMessage(e, t.common.errors));
    } finally {
      setLoading(false);
    }
  }

  const applyFilters = (next: UserSearch) => {
    setFilters(next);
    void load({ ...next, page: 1 });
  };

  /** A changed account replaces its row (and the open modal's copy). */
  function updated(account: UserAccount) {
    setPage((p) => ({ ...p, items: p.items.map((x) => (x.id === account.id ? account : x)) }));
    setSelected(account);
  }

  /** The row's actions, limited to what the signed-in role may do on this account. */
  function userActions(account: UserAccount) {
    const manageable = account.id !== session.user.id && canManageAccount(session.user.role, account.role);
    const active = account.status !== "DEACTIVATED";
    return (
      <RowActions>
        <IconAction label={u.viewDetails} icon={<EyeIcon />} onClick={() => setSelected(account)} />
        {manageable && <IconAction label={u.changeRoleAction} icon={<UserCogIcon />} tone="primary" onClick={() => setSelected(account)} />}
        {manageable && account.role === "STAFF" && active && (
          <IconAction label={u.assignAction} icon={<LinkIcon />} tone="primary" onClick={() => setAssigning(account)} />
        )}
        {manageable && (active
          ? <IconAction label={u.deactivateAction} icon={<UserXIcon />} tone="danger" disabled={busy === account.id} onClick={() => setDeactivating(account)} />
          : <IconAction label={u.reactivateAction} icon={<UserCheckIcon />} tone="success" disabled={busy === account.id} onClick={() => setActive(account, true)} />)}
      </RowActions>
    );
  }

  return (
    <div className="space-y-4">
      <form role="search" className="flex flex-wrap items-center gap-2"
        onSubmit={(e) => { e.preventDefault(); applyFilters(filters); }}>
        <label className="relative min-w-56 flex-1">
          <span className="sr-only">{u.searchLabel}</span>
          <SearchIcon className="pointer-events-none absolute start-2.5 top-1/2 size-3.5 -translate-y-1/2 text-fg-3" />
          <Input type="search" className="ps-8" placeholder={u.searchPlaceholder} maxLength={100}
            value={filters.q ?? ""} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
        </label>
        <NativeSelect aria-label={u.role} value={filters.role ?? ""}
          onChange={(e) => applyFilters({ ...filters, role: (e.target.value || undefined) as Role | undefined })}>
          <NativeSelectOption value="">{u.allRoles}</NativeSelectOption>
          {ALL_ROLES.map((r) => <NativeSelectOption key={r} value={r}>{t.roles[r]}</NativeSelectOption>)}
        </NativeSelect>
        <NativeSelect aria-label={u.status} value={filters.status ?? ""}
          onChange={(e) => applyFilters({ ...filters, status: (e.target.value || undefined) as AccountStatus | undefined })}>
          <NativeSelectOption value="">{u.allStatuses}</NativeSelectOption>
          {ACCOUNT_STATUSES.map((s) => <NativeSelectOption key={s} value={s}>{t.accountStatus[s]}</NativeSelectOption>)}
        </NativeSelect>
        <Button type="submit" variant="outline">{t.common.search}</Button>
        {assignableRoles(session.user.role).length > 0 && (
          <Button onClick={() => setCreating(true)} className="ms-auto">
            <PlusIcon />
            {t.create.open}
          </Button>
        )}
      </form>

      {error && <Notice tone="destructive">{error}</Notice>}

      <Card className={loading ? "overflow-hidden opacity-60 transition-opacity" : "overflow-hidden"} aria-busy={loading}>
        {page.items.length === 0 ? (
          <EmptyState icon={<UsersIcon />} title={u.empty} />
        ) : (
          <Table className="min-w-[40rem]">
            <TableHeader>
              <TableRow>
                <TableHead>{u.name}</TableHead><TableHead>{u.email}</TableHead><TableHead>{u.role}</TableHead>
                <TableHead>{u.status}</TableHead><TableHead className="text-end">{t.common.actions}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {page.items.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="font-medium">
                    {a.firstName} {a.lastName}
                    {a.id === session.user.id && <Badge variant="outline" className="ms-2">{u.you}</Badge>}
                  </TableCell>
                  <TableCell className="text-fg-2" dir="ltr">{a.email}</TableCell>
                  <TableCell><Badge variant={a.role === "PATIENT" ? "default" : "accent"}>{t.roles[a.role]}</Badge></TableCell>
                  <TableCell><Badge variant={accountTone[a.status]}>{t.accountStatus[a.status]}</Badge></TableCell>
                  <TableCell>
                    {userActions(a)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <nav aria-label={u.pages} className="flex items-center justify-between gap-3 text-ui text-fg-2">
        <span>{fill(u.total, { n: page.total })}</span>
        {page.totalPages > 1 && (
          <span className="flex items-center gap-2">
            <Button size="sm" variant="outline" disabled={loading || page.page <= 1}
              onClick={() => load({ ...filters, page: page.page - 1 })}>{u.previous}</Button>
            <span className="tabular-nums">{fill(u.pageOf, { page: page.page, pages: page.totalPages })}</span>
            <Button size="sm" variant="outline" disabled={loading || page.page >= page.totalPages}
              onClick={() => load({ ...filters, page: page.page + 1 })}>{u.next}</Button>
          </span>
        )}
      </nav>

      {deactivating && (
        <ConfirmDialog title={u.deactivateTitle}
          text={<><strong className="text-foreground">{deactivating.firstName} {deactivating.lastName}</strong> · {u.deactivateText}</>}
          confirmLabel={u.deactivate} cancelLabel={t.common.cancel} closeLabel={t.common.close} busy={busy === deactivating.id}
          onConfirm={() => setActive(deactivating, false)} onClose={() => setDeactivating(null)} />
      )}

      {creating && (
        <CreateUserModal session={session} t={t} onClose={() => setCreating(false)}
          // The new account goes on top of the list until the next search.
          onCreated={(account) => setPage((p) => ({ ...p, items: [account, ...p.items], total: p.total + 1 }))} />
      )}

      {selected && (
        <UserDetailsModal account={selected} session={session} locale={locale} t={t}
          onClose={() => setSelected(null)} onChanged={updated}
          // One modal at a time: the details make way for the assignments.
          onAssign={(account) => { setSelected(null); setAssigning(account); }} />
      )}

      {assigning && (
        <StaffAssignmentsModal account={assigning} session={session} t={t} onClose={() => setAssigning(null)} />
      )}
    </div>
  );
}
