import { AppointmentList } from "@/components/patient/appointment-list";
import { SearchIcon } from "@/components/icons";
import Link from "next/link";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listMyAppointments } from "@/lib/api/appointments";
import { todayIso } from "@/lib/api/mock-data";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

export default async function AppointmentsPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("patient")]);
  const appointments = await listMyAppointments(session);
  const a = t.patient.appointments;
  return (
    <>
      <PageHeader title={a.title} subtitle={a.subtitle}
        actions={<Button asChild><Link href={`/${locale}/patient/doctors`}><SearchIcon />{a.bookNew}</Link></Button>} />
      <AppointmentList initial={appointments} today={todayIso()} session={clientSession(session)} locale={locale}
        t={{ specialties: t.specialties, appointmentStatus: t.appointmentStatus, common: t.common, appointments: a }} />
    </>
  );
}
