import { ReportForm } from "@/components/doctor/report-form";
import { ReportIcon } from "@/components/icons";
import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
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
  const pending = agenda.filter((a) => a.status === "COMPLETED" && !a.hasReport);
  const preselected = typeof query.appointment === "string" ? query.appointment : undefined;
  const r = t.doctor.reports;

  return (
    <>
      <PageHeader title={r.title} subtitle={r.subtitle} />
      <div className="grid items-start gap-4 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <ReportForm appointments={pending} preselected={preselected} session={clientSession(session)} t={{ reports: r, common: t.common }} />
        </div>
        <Card className="overflow-hidden lg:col-span-2">
          <CardHeader><CardTitle>{r.recent}</CardTitle></CardHeader>
          {reports.length === 0 ? (
            <EmptyState size="sm" icon={<ReportIcon />} title={r.empty} />
          ) : (
            <ul className="divide-y divide-divider">
              {reports.map((rep) => (
                <li key={rep.id} className="px-4 py-3">
                  <p className="font-medium">{rep.patientName}</p>
                  <p className="text-xs text-fg-3">{formatDate(locale, rep.date)}</p>
                  <p className="mt-1 text-ui text-fg-2" lang="en">{rep.diagnosis}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
