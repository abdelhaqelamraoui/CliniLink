import { DoctorsManager } from "@/components/admin/doctors-manager";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listAllDoctors, listFacilities } from "@/lib/api/doctors";
import type { UserAccount } from "@/lib/api/types";
import { getSession } from "@/lib/auth/session";
import { canManageUsers, searchUsers } from "@/lib/api/users";

export default async function AdminDoctorsPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  // Showing, hiding and adding doctors: ADMIN and SUPER_ADMIN (doctor-availability-service answers 403 to STAFF).
  const canEdit = canManageUsers(session.user.role);
  const [doctors, facilities, accounts] = await Promise.all([
    listAllDoctors(session),
    canEdit ? listFacilities() : Promise.resolve([]),
    canEdit ? searchUsers(session, { role: "DOCTOR", limit: 100 }).then((p) => p.items) : Promise.resolve([] as UserAccount[]),
  ]);
  // Doctor accounts (user-auth-service) that have no profile yet (doctor-availability-service).
  const withProfile = new Set(doctors.map((d) => d.id));
  const free = accounts.filter((a) => !withProfile.has(a.id) && a.status !== "DEACTIVATED");
  return (
    <DoctorsManager initial={doctors} accounts={free} facilities={facilities} locale={locale} canEdit={canEdit}
      t={{ doctors: t.admin.doctors, specialties: t.specialties, common: t.common }} />
  );
}
