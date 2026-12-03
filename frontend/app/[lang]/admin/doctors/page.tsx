import { DoctorsTable } from "@/components/admin/doctors-table";
import { PlusIcon } from "@/components/icons";
import { Button, Card, PageHeader } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listAllDoctors } from "@/lib/api/doctors";
import { requireSession } from "@/lib/session";

export default async function AdminDoctorsPage() {
  const [locale, t] = await Promise.all([getLocale(), getDictionary(), requireSession("/admin/doctors")]);
  const doctors = await listAllDoctors();
  const d = t.admin.doctors;
  return (
    <>
      {/* TODO(api): "Add a doctor" opens a form that calls POST /doctors (Doctor & Facility Service). */}
      <PageHeader title={d.title} subtitle={d.subtitle} actions={<Button disabled><PlusIcon className="size-4" />{d.add}</Button>} />
      <Card><DoctorsTable initial={doctors} locale={locale} t={{ doctors: d, specialties: t.specialties, errors: t.common.errors }} /></Card>
    </>
  );
}
