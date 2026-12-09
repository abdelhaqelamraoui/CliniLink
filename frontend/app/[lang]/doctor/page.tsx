import { AgendaTable } from "@/components/doctor/agenda-table";
import { CalendarIcon, CheckIcon, QueueIcon, UserIcon } from "@/components/icons";
import Link from "next/link";
import { PageHeader } from "@/components/common/page-header";
import { Stat, StatGrid } from "@/components/common/stat";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listDoctorAppointments } from "@/lib/api/appointments";
import { todayIso } from "@/lib/api/mock-data";
import { getDoctorQueue } from "@/lib/api/queues";
import { fill, formatDate } from "@/lib/format";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

export default async function DoctorToday() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("doctor")]);
  const doctorId = session.user.id; // a doctor's account id is their doctor id (token sub)
  const [agenda, queue] = await Promise.all([
    listDoctorAppointments(session, doctorId, todayIso()),
    getDoctorQueue(session, doctorId),
  ]);
  const d = t.doctor.today;
  const active = agenda.filter((a) => a.status !== "CANCELLED");

  return (
    <>
      <PageHeader
        title={fill(d.title, { name: `Dr. ${session.user.lastName}` })}
        subtitle={`${d.subtitle} ${formatDate(locale, todayIso(), "long")}`}
        actions={<Button asChild><Link href={`/${locale}/doctor/queue`}><QueueIcon />{d.openQueue}</Link></Button>}
      />
      <StatGrid>
        <Stat label={d.stats.appointments} value={active.length} icon={<CalendarIcon />} />
        <Stat label={d.stats.checkedIn} value={active.filter((a) => a.status === "CHECKED_IN").length} icon={<UserIcon />} />
        <Stat label={d.stats.waiting} value={queue.waiting_count} icon={<QueueIcon />} />
        <Stat label={d.stats.done} value={active.filter((a) => a.status === "COMPLETED").length} icon={<CheckIcon />} />
      </StatGrid>
      <Card className="overflow-hidden">
        <CardHeader><CalendarIcon /><CardTitle>{d.agenda}</CardTitle></CardHeader>
        <AgendaTable initial={agenda} session={clientSession(session)} locale={locale}
          t={{ today: d, appointmentStatus: t.appointmentStatus, errors: t.common.errors }} />
      </Card>
    </>
  );
}
