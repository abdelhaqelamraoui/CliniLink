import { UsersTable } from "@/components/admin/users-table";
import { Notice, PageHeader } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { canManageUsers, searchUsers } from "@/lib/api/users";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

export default async function UsersPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  const u = t.admin.users;
  // STAFF share the back-office but may not read other accounts (user-auth-service answers 403).
  if (!canManageUsers(session.user.role)) {
    return (
      <>
        <PageHeader title={u.title} subtitle={u.subtitle} />
        <Notice tone="amber">{u.adminsOnly}</Notice>
      </>
    );
  }
  const initial = await searchUsers(session);
  return (
    <>
      <PageHeader title={u.title} subtitle={u.subtitle} />
      <UsersTable initial={initial} session={clientSession(session)} locale={locale}
        t={{ users: u, create: t.admin.createUser, assignments: t.admin.assignments, roles: t.roles, accountStatus: t.accountStatus, common: t.common }} />
    </>
  );
}
