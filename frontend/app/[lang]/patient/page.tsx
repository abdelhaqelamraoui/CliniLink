import Link from "next/link";
import { AppointmentSummary } from "@/components/patient/appointment-summary";
import { ArrowIcon, CalendarIcon, QueueIcon, ReportIcon, SearchIcon } from "@/components/icons";
import { EmptyState } from "@/components/common/empty-state";
import { LiveBadge } from "@/components/common/live-badge";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardHeader, CardTitle } from "@/components/ui/card";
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

  const seeAll = (href: string) => (
    <Button asChild variant="ghost" size="sm" className="text-primary hover:text-primary"><Link href={href}>{t.common.seeAll}</Link></Button>
  );

  return (
    <>
      <PageHeader title={fill(h.greeting, { name: session.user.firstName })} subtitle={h.subtitle}
        actions={<Button asChild><Link href={`${base}/doctors`}><SearchIcon />{h.findDoctor}</Link></Button>} />

      <div className="grid items-start gap-4 lg:grid-cols-2">
        {live ? (
          <Card className="overflow-hidden border-[color-mix(in_srgb,var(--primary)_35%,var(--border))]">
            <CardHeader className="bg-[color-mix(in_srgb,var(--primary)_6%,transparent)]">
              <QueueIcon className="text-primary!" />
              <CardTitle>{h.liveQueue}</CardTitle>
              <CardAction><LiveBadge label={t.screen.live} /></CardAction>
            </CardHeader>
            <div className="grid grid-cols-3 divide-x text-center rtl:divide-x-reverse">
              <div className="px-3 py-4">
                <p className="text-xs text-fg-3">{t.patient.queue.yourPosition}</p>
                <p className="mt-1 text-[32px] leading-none font-semibold tabular-nums text-primary">{live.entry.position || "→"}</p>
              </div>
              <div className="px-3 py-4">
                <p className="text-xs text-fg-3">{t.patient.queue.estimated}</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums" dir="ltr">{formatTime(live.entry.scheduled_start)}</p>
              </div>
              <div className="px-3 py-4">
                <p className="text-xs text-fg-3">{t.screen.doctor}</p>
                <p className="mt-1 font-medium">{liveName}</p>
              </div>
            </div>
            <div className="flex items-center justify-between gap-3 border-t px-4 py-2.5">
              <p className="text-ui font-medium text-primary">
                {live.entry.position === 0 ? h.yourTurn : ahead === 1 ? h.aheadOne : fill(h.ahead, { n: ahead })}
              </p>
              <Button asChild variant="ghost" size="sm">
                <Link href={`${base}/queue`}>{h.viewQueue}<ArrowIcon className="rtl:-scale-x-100" /></Link>
              </Button>
            </div>
          </Card>
        ) : null}

        <Card>
          <CardHeader><CalendarIcon /><CardTitle>{h.nextAppointment}</CardTitle></CardHeader>
          {next ? (
            <div className="p-4"><AppointmentSummary a={next} locale={locale} t={t} /></div>
          ) : (
            <EmptyState size="sm" icon={<CalendarIcon />} title={h.noUpcoming}
              action={<Button asChild variant="outline" size="sm"><Link href={`${base}/doctors`}>{h.findDoctor}</Link></Button>} />
          )}
        </Card>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <CardHeader><CardTitle>{h.upcoming}</CardTitle><CardAction>{seeAll(`${base}/appointments`)}</CardAction></CardHeader>
          {upcoming.length === 0 ? (
            <EmptyState size="sm" icon={<CalendarIcon />} title={h.noUpcoming} />
          ) : (
            <ul className="divide-y divide-divider">
              {upcoming.map((a) => <li key={a.id} className="p-4"><AppointmentSummary a={a} locale={locale} t={t} /></li>)}
            </ul>
          )}
        </Card>
        <Card className="overflow-hidden">
          <CardHeader><CardTitle>{h.recentReports}</CardTitle><CardAction>{seeAll(`${base}/reports`)}</CardAction></CardHeader>
          {reports.length === 0 ? (
            <EmptyState size="sm" icon={<ReportIcon />} title={h.noReports} />
          ) : (
            <ul className="divide-y divide-divider">
              {reports.slice(0, 3).map((r) => (
                <li key={r.id}>
                  <Link href={`${base}/reports#${r.id}`} className="flex items-center gap-3 px-4 py-3 transition-colors hover:bg-surface-2">
                    <span className="grid size-8 shrink-0 place-items-center rounded-md bg-[color-mix(in_srgb,var(--blue)_10%,transparent)] text-info"><ReportIcon className="size-4" /></span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium">{r.diagnosis}</p>
                      <p className="text-xs text-fg-3">{r.doctorName} · {formatDate(locale, r.date)}</p>
                    </div>
                    <ArrowIcon className="size-4 text-fg-4 rtl:-scale-x-100" />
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
