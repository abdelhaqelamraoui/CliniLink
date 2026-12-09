import { UsersTable } from "@/components/admin/users-table";
import { PageHeader } from "@/components/ui";
import { getDictionary } from "@/i18n/get-dictionary";
import { listStaff } from "@/lib/api/admin";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

export default async function UsersPage() {
  const [t, session] = await Promise.all([getDictionary(), getSession("admin")]);
  const staff = await listStaff(session);
  return (
    <>
      <PageHeader title={t.admin.users.title} subtitle={t.admin.users.subtitle} />
      <UsersTable initial={staff} session={clientSession(session)} t={{ users: t.admin.users, roles: t.roles, common: t.common }} />
    </>
  );
}
