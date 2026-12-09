import { UsersTable } from "@/components/admin/users-table";
import { Notice } from "@/components/common/notice";
import { PageHeader } from "@/components/common/page-header";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { ALL_ROLES, canManageUsers, searchUsers } from "@/lib/api/users";
import type { Role } from "@/lib/api/types";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

export default async function UsersPage({ searchParams }: PageProps<"/[lang]/admin/users">) {
  const [locale, t, session, query] = await Promise.all([getLocale(), getDictionary(), getSession("admin"), searchParams]);
  // ?role=DOCTOR (from the roles page) opens the list filtered on that role.
  const role = ALL_ROLES.find((r) => r === query.role) as Role | undefined;
  const u = t.admin.users;
  // STAFF share the back-office but may not read other accounts (user-auth-service answers 403).
  if (!canManageUsers(session.user.role)) {
    return (
      <>
        <PageHeader title={u.title} subtitle={u.subtitle} />
        <Notice tone="warning">{u.adminsOnly}</Notice>
      </>
    );
  }
  const initial = await searchUsers(session, { role });
  return (
    <>
      <PageHeader title={u.title} subtitle={u.subtitle} />
      <UsersTable key={role ?? "all"} initial={initial} initialRole={role} session={clientSession(session)} locale={locale}
        t={{ users: u, create: t.admin.createUser, assignments: t.admin.assignments, roles: t.roles, accountStatus: t.accountStatus, common: t.common }} />
    </>
  );
}
