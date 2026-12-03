"use client";

import { useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { inviteStaff, setStaffActive } from "@/lib/api/admin";
import type { Role, StaffMember } from "@/lib/api/types";
import { assignableRoles, canManageAccount } from "@/lib/access";
import { errorMessage } from "@/lib/errors";
import type { Session } from "@/lib/user";
import { Badge, Button, Card, CardHeader, Field, Input, Notice, Select, Table, td, th } from "../ui";
import { PlusIcon } from "../icons";

type Text = { users: Dictionary["admin"]["users"]; roles: Dictionary["roles"]; common: Dictionary["common"] };

export function UsersTable({ initial, session, t }: { initial: StaffMember[]; session: Session; t: Text }) {
  const [items, setItems] = useState(initial);
  const [status, setStatus] = useState<{ tone: "emerald" | "rose"; text: string } | null>(null);
  const [form, setForm] = useState({ firstName: "", lastName: "", email: "", role: "STAFF" as Role, facilityName: "" });
  const u = t.users;

  async function toggle(m: StaffMember) {
    try {
      const updated = await setStaffActive(session, m.id, !m.active);
      setItems((prev) => prev.map((x) => (x.id === m.id ? updated : x)));
    } catch (e) {
      setStatus({ tone: "rose", text: errorMessage(e, t.common.errors) });
    }
  }

  async function invite(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await inviteStaff(session, form);
      setItems((prev) => [...prev, created]);
      setForm({ firstName: "", lastName: "", email: "", role: "STAFF", facilityName: "" });
      setStatus({ tone: "emerald", text: u.invited });
    } catch (err) {
      setStatus({ tone: "rose", text: errorMessage(err, t.common.errors) });
    }
  }

  const roles = assignableRoles(session.user.role);
  const canGrantAdmin = roles.includes("ADMIN");

  return (
    <div className="space-y-6">
      <Card>
        <Table>
          <thead className="border-b border-slate-100 bg-slate-50/60">
            <tr><th className={th}>{u.name}</th><th className={th}>{u.email}</th><th className={th}>{u.role}</th><th className={th}>{u.facility}</th><th className={th}>{u.status}</th><th className={th}><span className="sr-only">Actions</span></th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((m) => (
              <tr key={m.id}>
                <td className={`${td} font-medium text-slate-900`}>{m.firstName} {m.lastName}</td>
                <td className={td} dir="ltr">{m.email}</td>
                <td className={td}><Badge tone={m.role === "STAFF" ? "slate" : "blue"}>{t.roles[m.role]}</Badge></td>
                <td className={td}>{m.facilityName}</td>
                <td className={td}><Badge tone={m.active ? "emerald" : "slate"}>{m.active ? u.active : u.inactive}</Badge></td>
                <td className={`${td} text-end`}>
                  {canManageAccount(session.user, m) && (
                    <Button size="sm" variant="ghost" onClick={() => toggle(m)}>{m.active ? u.disable : u.enable}</Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>

      <Card>
        <CardHeader title={u.invite} icon={<PlusIcon className="size-5" />} />
        <form onSubmit={invite} className="grid gap-3 p-5 sm:grid-cols-2 lg:grid-cols-5 lg:items-end">
          <Field label={u.name}><Input required value={form.firstName} onChange={(e) => setForm({ ...form, firstName: e.target.value })} autoComplete="off" /></Field>
          <Field label="&nbsp;"><Input required value={form.lastName} onChange={(e) => setForm({ ...form, lastName: e.target.value })} aria-label={u.name} autoComplete="off" /></Field>
          <Field label={u.email}><Input type="email" required dir="ltr" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} autoComplete="off" /></Field>
          <Field label={u.role} hint={canGrantAdmin ? undefined : u.onlySuper}>
            <Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
              {roles.map((r) => <option key={r} value={r}>{t.roles[r]}</option>)}
            </Select>
          </Field>
          <Button type="submit">{u.invite}</Button>
          {status && <div className="sm:col-span-2 lg:col-span-5"><Notice tone={status.tone}>{status.text}</Notice></div>}
        </form>
      </Card>
    </div>
  );
}
