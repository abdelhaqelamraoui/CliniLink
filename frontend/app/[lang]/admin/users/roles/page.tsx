import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { IconAction, RowActions } from "@/components/common/row-actions";
import { CheckIcon, KeyIcon, ShieldIcon, UsersIcon } from "@/components/icons";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import type { Role } from "@/lib/api/types";
import { ALL_ROLES, assignableRoles, searchUsers } from "@/lib/api/users";
import { getSession } from "@/lib/auth/session";
import { fill } from "@/lib/format";
import { PERMISSIONS, ROLE_PERMISSIONS } from "@/lib/roles";
import { cn } from "@/lib/utils";

/** Accent per role, from the least to the most privileged. */
const roleTone: Record<Role, string> = {
  PATIENT: "bg-[color-mix(in_srgb,var(--blue)_10%,transparent)] text-info",
  DOCTOR: "bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] text-primary",
  STAFF: "bg-[color-mix(in_srgb,var(--violet)_10%,transparent)] text-violet",
  ADMIN: "bg-[color-mix(in_srgb,var(--amber)_12%,transparent)] text-warning",
  SUPER_ADMIN: "bg-[color-mix(in_srgb,var(--red)_10%,transparent)] text-danger",
};

/**
 * Roles & permissions (SUPER_ADMIN): each role with what it may do, how many accounts hold it and
 * which roles it may give; then the full permission matrix. Roles are fixed by the shared policy:
 * people change role from their account (Users).
 */
export default async function RolesPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  const r = t.admin.roles;
  if (session.user.role !== "SUPER_ADMIN") {
    return (
      <>
        <PageHeader title={r.title} subtitle={r.subtitle} />
        <Notice tone="warning">{r.superOnly}</Notice>
      </>
    );
  }

  // Members per role: one small search each (only the total is used).
  const totals = await Promise.all(ALL_ROLES.map((role) => searchUsers(session, { role, limit: 1 }).then((p) => p.total)));
  const members = Object.fromEntries(ALL_ROLES.map((role, i) => [role, totals[i]])) as Record<Role, number>;

  return (
    <>
      <PageHeader title={r.title} subtitle={r.subtitle} />
      <Notice tone="info">{r.policyNote}</Notice>

      <div className="flex flex-col gap-3">
        {ALL_ROLES.map((role) => {
          const assignable = assignableRoles(role);
          return (
            <Card key={role} className="grid gap-5 p-5 lg:grid-cols-[minmax(0,17rem)_minmax(0,1fr)_minmax(0,13rem)] lg:items-start">
              <div className="flex items-start gap-3">
                <span className={cn("grid size-11 shrink-0 place-items-center rounded-xl", roleTone[role])}>
                  {role === "ADMIN" || role === "SUPER_ADMIN" ? <ShieldIcon className="size-5" /> : <KeyIcon className="size-5" />}
                </span>
                <div className="min-w-0">
                  <h2 className="font-semibold text-navy">{t.roles[role]}</h2>
                  <p className="mt-0.5 text-ui leading-relaxed text-fg-2">{r.descriptions[role]}</p>
                </div>
              </div>
              <div className="lg:border-s lg:border-divider lg:ps-5">
                <p className="text-xs font-medium text-fg-3">{r.permissions} · <span className="tabular-nums">{ROLE_PERMISSIONS[role].length}</span></p>
                <ul className="mt-2 flex flex-wrap gap-1.5">
                  {ROLE_PERMISSIONS[role].map((p) => (
                    <li key={p}><Badge variant="outline" className="font-normal">{r.permissionLabels[p]}</Badge></li>
                  ))}
                </ul>
              </div>
              <div className="flex items-start justify-between gap-3 lg:border-s lg:border-divider lg:ps-5">
                <div className="min-w-0 space-y-1.5">
                  <p className="text-ui font-semibold tabular-nums">{fill(r.members, { n: members[role] })}</p>
                  <p className="text-xs text-fg-3">
                    {assignable.length > 0
                      ? <>{r.canAssign}: <span className="text-fg-2">{assignable.map((x) => t.roles[x]).join(", ")}</span></>
                      : r.assignNone}
                  </p>
                </div>
                <RowActions>
                  <IconAction label={r.viewMembers} icon={<UsersIcon />} tone="primary" href={`/${locale}/admin/users?role=${role}`} />
                </RowActions>
              </div>
            </Card>
          );
        })}
      </div>

      <Card className="overflow-hidden">
        <CardHeader><ShieldIcon className="size-4 text-fg-3" /><CardTitle>{r.matrix}</CardTitle></CardHeader>
        <Table className="min-w-[44rem]">
          <TableHeader>
            <TableRow>
              <TableHead>{r.permission}</TableHead>
              {ALL_ROLES.map((role) => <TableHead key={role} className="text-center">{t.roles[role]}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {PERMISSIONS.map((p) => (
              <TableRow key={p}>
                <TableCell>
                  <span className="block font-medium">{r.permissionLabels[p]}</span>
                  <code className="font-mono text-2xs text-fg-4" dir="ltr">{p}</code>
                </TableCell>
                {ALL_ROLES.map((role) => (
                  <TableCell key={role} className="text-center">
                    {ROLE_PERMISSIONS[role].includes(p)
                      ? <span className="inline-grid size-6 place-items-center rounded-full bg-[color-mix(in_srgb,var(--green)_13%,transparent)] text-success"><CheckIcon className="size-3.5" strokeWidth={2.6} /><span className="sr-only">✓</span></span>
                      : <span className="text-fg-4" aria-label="—">—</span>}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>

    </>
  );
}
