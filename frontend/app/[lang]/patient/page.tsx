import Link from "next/link";
import { AppointmentSummary } from "@/components/patient/appointment-summary";
import { ArrowIcon, CalendarIcon, QueueIcon, ReportIcon, SearchIcon } from "@/components/icons";
import { ButtonLink, Card, CardHeader, EmptyState, LiveDot } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listMyAppointments } from "@/lib/api/appointments";
import { getMyQueues } from "@/lib/api/queues";
import { listMyReports } from "@/lib/api/reports";
import { fill, formatDate, formatTime } from "@/lib/format";
import { getSession } from "@/lib/auth/session";
import { queueOwnerNames } from "@/lib/names";

export default async function PatientHome() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("patient")]);
  const [appointments, myQueues, reports] = await Promise.all([
    listMyAppointments(session),
    getMyQueues(session),
    listMyReports(session),
  ]);
  const upcoming = appointments
    .filter((a) => a.status === "CONFIRMED" || a.status === "CHECKED_IN")
    .sort((a, b) => a.start.localeCompare(b.start));
  const next = upcoming[0];
  const live = myQueues[0];
  const liveName = live ? (await queueOwnerNames([live], session))(live) : "";
  const h = t.patient.home;
  const base = `/${locale}/patient`;
  const ahead = live ? Math.max(live.entry.position - 1, 0) : 0;

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">{fill(h.greeting, { name: session.user.firstName })}</h1>
          <p className="mt-1 text-slate-600">{h.subtitle}</p>
        </div>
        <ButtonLink href={`${base}/doctors`}><SearchIcon className="size-4" />{h.findDoctor}</ButtonLink>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {live ? (
          <Card className="overflow-hidden">
            <div className="flex items-center gap-3 bg-gradient-to-br from-teal-600 to-sky-600 px-5 py-4 text-white">
              <QueueIcon className="size-5" />
              <h2 className="font-semibold">{h.liveQueue}</h2>
              <span className="ms-auto"><LiveDot label={t.screen.live} /></span>
            </div>
            <div className="grid grid-cols-3 gap-2 p-5 text-center">
              <div>
                <p className="text-xs text-slate-500">{t.patient.queue.yourPosition}</p>
                <p className="mt-1 text-4xl font-bold tabular-nums text-teal-700">{live.entry.position || "→"}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">{t.patient.queue.estimated}</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900" dir="ltr">{formatTime(live.entry.scheduled_start)}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">{t.screen.doctor}</p>
                <p className="mt-1 text-sm font-semibold text-slate-900">{liveName}</p>
              </div>
            </div>
            <div className="flex items-center justify-between gap-3 border-t border-slate-100 px-5 py-3">
              <p className="text-sm font-medium text-teal-700">
                {live.entry.position === 0 ? h.yourTurn : ahead === 1 ? h.aheadOne : fill(h.ahead, { n: ahead })}
              </p>
              <Link href={`${base}/queue`} className="inline-flex items-center gap-1 text-sm font-semibold text-teal-700 hover:text-teal-900">
                {h.viewQueue}<ArrowIcon className="size-4 rtl:-scale-x-100" />
              </Link>
            </div>
          </Card>
        ) : null}

        <Card>
          <CardHeader title={h.nextAppointment} icon={<CalendarIcon className="size-5" />} />
          {next ? (
            <div className="p-5"><AppointmentSummary a={next} locale={locale} t={t} /></div>
          ) : (
            <EmptyState icon={<CalendarIcon className="size-6" />} title={h.noUpcoming} action={<ButtonLink href={`${base}/doctors`} variant="secondary" size="sm">{h.findDoctor}</ButtonLink>} />
          )}
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={h.upcoming} action={<Link href={`${base}/appointments`} className="text-sm font-semibold text-teal-700 hover:text-teal-900">{t.common.seeAll}</Link>} />
          {upcoming.length === 0 ? (
            <EmptyState title={h.noUpcoming} />
          ) : (
            <ul className="divide-y divide-slate-100">
              {upcoming.map((a) => <li key={a.id} className="p-5"><AppointmentSummary a={a} locale={locale} t={t} /></li>)}
            </ul>
          )}
        </Card>
        <Card>
          <CardHeader title={h.recentReports} action={<Link href={`${base}/reports`} className="text-sm font-semibold text-teal-700 hover:text-teal-900">{t.common.seeAll}</Link>} />
          {reports.length === 0 ? (
            <EmptyState icon={<ReportIcon className="size-6" />} title={h.noReports} />
          ) : (
            <ul className="divide-y divide-slate-100">
              {reports.slice(0, 3).map((r) => (
                <li key={r.id}>
                  <Link href={`${base}/reports#${r.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-slate-50">
                    <span className="grid size-10 place-items-center rounded-xl bg-blue-50 text-blue-700"><ReportIcon className="size-5" /></span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium text-slate-900">{r.diagnosis}</p>
                      <p className="text-sm text-slate-500">{r.doctorName} · {formatDate(locale, r.date)}</p>
                    </div>
                    <ArrowIcon className="size-4 text-slate-400 rtl:-scale-x-100" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
