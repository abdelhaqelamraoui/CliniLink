import { DoctorsTable } from "@/components/admin/doctors-table";
import { PlusIcon } from "@/components/icons";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listAllDoctors } from "@/lib/api/doctors";
import { getSession } from "@/lib/auth/session";
import { canManageUsers } from "@/lib/api/users";
import { Notice } from "@/components/common/notice";

export default async function AdminDoctorsPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  const doctors = await listAllDoctors(session);
  const d = t.admin.doctors;
  // Showing and hiding doctors: ADMIN and SUPER_ADMIN (doctor-availability-service answers 403 to STAFF).
  const canEdit = canManageUsers(session.user.role);
  return (
    <>
      {/* TODO(api): "Add a doctor" opens a form that calls POST /doctors (Doctor & Facility Service). */}
      <PageHeader title={d.title} subtitle={d.subtitle} actions={canEdit ? <Button disabled><PlusIcon />{d.add}</Button> : undefined} />
      {!canEdit && <Notice tone="info">{d.readOnly}</Notice>}
      <Card className="overflow-hidden"><DoctorsTable initial={doctors} locale={locale} canEdit={canEdit} t={{ doctors: d, specialties: t.specialties, common: t.common }} /></Card>
    </>
  );
}
