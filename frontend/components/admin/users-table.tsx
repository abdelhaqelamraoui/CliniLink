"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import { ACCOUNT_STATUSES, ALL_ROLES, assignableRoles, searchUsers } from "@/lib/api/users";
import type { AccountStatus, Role, UserAccount, UserPage, UserSearch } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { fill } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Badge, Button, Card, EmptyState, Input, Notice, Select, Table, td, th } from "../ui";
import { PlusIcon, SearchIcon, UsersIcon } from "../icons";
import { CreateUserModal, type CreateUserText } from "./create-user-modal";
import { StaffAssignmentsModal, type AssignmentsText } from "./staff-assignments-modal";
import { statusTone, UserDetailsModal, type UsersText } from "./user-details-modal";

/**
 * Every account of user-auth-service (/admin/users), for ADMIN and SUPER_ADMIN: search by name or
 * email, filter by role and status, page through the results. A row opens the account's modal.
 */
export function UsersTable({ initial, session, locale, t }: {
  initial: UserPage;
  session: Session;
  locale: Locale;
  t: UsersText & { create: CreateUserText["create"]; assignments: AssignmentsText["assignments"] };
}) {
  const [page, setPage] = useState(initial);
  const [filters, setFilters] = useState<UserSearch>({ q: "", role: undefined, status: undefined });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<UserAccount | null>(null);
  const [creating, setCreating] = useState(false);
  const [assigning, setAssigning] = useState<UserAccount | null>(null);
  const u = t.users;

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

  return (
    <div className="space-y-4">
      <form role="search" className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => { e.preventDefault(); applyFilters(filters); }}>
        <label className="relative min-w-56 flex-1">
          <span className="sr-only">{u.searchLabel}</span>
          <SearchIcon className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
          <Input type="search" className="ps-9" placeholder={u.searchPlaceholder} maxLength={100}
            value={filters.q ?? ""} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
        </label>
        <Select aria-label={u.role} className="w-auto" value={filters.role ?? ""}
          onChange={(e) => applyFilters({ ...filters, role: (e.target.value || undefined) as Role | undefined })}>
          <option value="">{u.allRoles}</option>
          {ALL_ROLES.map((r) => <option key={r} value={r}>{t.roles[r]}</option>)}
        </Select>
        <Select aria-label={u.status} className="w-auto" value={filters.status ?? ""}
          onChange={(e) => applyFilters({ ...filters, status: (e.target.value || undefined) as AccountStatus | undefined })}>
          <option value="">{u.allStatuses}</option>
          {ACCOUNT_STATUSES.map((s) => <option key={s} value={s}>{t.accountStatus[s]}</option>)}
        </Select>
        <Button type="submit" variant="secondary">{t.common.search}</Button>
        {assignableRoles(session.user.role).length > 0 && (
          <Button onClick={() => setCreating(true)} className="ms-auto">
            <PlusIcon className="size-4" />
            {t.create.open}
          </Button>
        )}
      </form>

      {error && <Notice tone="rose">{error}</Notice>}

      <Card className={loading ? "opacity-60 transition-opacity" : undefined} aria-busy={loading}>
        {page.items.length === 0 ? (
          <EmptyState icon={<UsersIcon className="size-6" />} title={u.empty} />
        ) : (
          <Table>
            <thead className="border-b border-slate-100 bg-slate-50/60">
              <tr>
                <th className={th}>{u.name}</th><th className={th}>{u.email}</th><th className={th}>{u.role}</th>
                <th className={th}>{u.status}</th><th className={th}><span className="sr-only">{u.details}</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {page.items.map((a) => (
                <tr key={a.id} className="hover:bg-slate-50/60">
                  <td className={`${td} font-medium text-slate-900`}>
                    {a.firstName} {a.lastName}
                    {a.id === session.user.id && <Badge tone="teal" className="ms-2">{u.you}</Badge>}
                  </td>
                  <td className={td} dir="ltr">{a.email}</td>
                  <td className={td}><Badge tone={a.role === "PATIENT" ? "slate" : "blue"}>{t.roles[a.role]}</Badge></td>
                  <td className={td}><Badge tone={statusTone[a.status]}>{t.accountStatus[a.status]}</Badge></td>
                  <td className={`${td} text-end`}>
                    <Button size="sm" variant="ghost" onClick={() => setSelected(a)}>{u.details}</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <nav aria-label={u.pages} className="flex items-center justify-between gap-3 text-sm text-slate-600">
        <span>{fill(u.total, { n: page.total })}</span>
        {page.totalPages > 1 && (
          <span className="flex items-center gap-2">
            <Button size="sm" variant="secondary" disabled={loading || page.page <= 1}
              onClick={() => load({ ...filters, page: page.page - 1 })}>{u.previous}</Button>
            <span>{fill(u.pageOf, { page: page.page, pages: page.totalPages })}</span>
            <Button size="sm" variant="secondary" disabled={loading || page.page >= page.totalPages}
              onClick={() => load({ ...filters, page: page.page + 1 })}>{u.next}</Button>
          </span>
        )}
      </nav>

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
