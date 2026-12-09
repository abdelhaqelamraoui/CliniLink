import { ReportForm } from "@/components/doctor/report-form";
import { ReportIcon } from "@/components/icons";
import { Card, CardHeader, EmptyState, PageHeader } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listDoctorAppointments } from "@/lib/api/appointments";
import { todayIso } from "@/lib/api/mock-data";
import { listDoctorReports } from "@/lib/api/reports";
import { formatDate } from "@/lib/format";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

export default async function DoctorReportsPage({ searchParams }: PageProps<"/[lang]/doctor/reports">) {
  const [locale, t, session, query] = await Promise.all([getLocale(), getDictionary(), getSession("doctor"), searchParams]);
  const [agenda, reports] = await Promise.all([
    listDoctorAppointments(session, session.user.id, todayIso()),
    listDoctorReports(session, session.user.id),
  ]);
  const pending = agenda.filter((a) => (a.status === "COMPLETED" || a.status === "CHECKED_IN") && !a.hasReport);
  const preselected = typeof query.appointment === "string" ? query.appointment : undefined;
  const r = t.doctor.reports;

  return (
    <>
      <PageHeader title={r.title} subtitle={r.subtitle} />
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <ReportForm appointments={pending} preselected={preselected} session={clientSession(session)} t={{ reports: r, common: t.common }} />
        </div>
        <Card className="lg:col-span-2">
          <CardHeader title={r.recent} />
          {reports.length === 0 ? (
            <EmptyState icon={<ReportIcon className="size-6" />} title={r.empty} />
          ) : (
            <ul className="divide-y divide-slate-100">
              {reports.map((rep) => (
                <li key={rep.id} className="px-5 py-4">
                  <p className="font-medium text-slate-900">{rep.patientName}</p>
                  <p className="text-sm text-slate-500">{formatDate(locale, rep.date)}</p>
                  <p className="mt-1 text-sm text-slate-700" lang="en">{rep.diagnosis}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
