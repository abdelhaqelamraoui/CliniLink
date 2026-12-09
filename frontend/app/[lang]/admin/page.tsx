import { QueueSummary, queueKey } from "@/components/admin/queue-summary";
import { CalendarIcon, ClockIcon, QueueIcon, StethoscopeIcon, XIcon } from "@/components/icons";
import Link from "next/link";
import { PageHeader, SectionTitle } from "@/components/common/page-header";
import { Stat, StatGrid } from "@/components/common/stat";
import { Button } from "@/components/ui/button";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getOverview } from "@/lib/api/admin";
import { listQueues } from "@/lib/api/queues";
import { fill } from "@/lib/format";
import { queueOwnerNames } from "@/lib/names";
import { getSession } from "@/lib/auth/session";

export default async function AdminOverview() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  const queues = await listQueues(session);
  const overview = await getOverview(session, queues);
  const o = t.admin.overview;
  const busiest = [...queues].sort((a, b) => b.waiting_count - a.waiting_count).slice(0, 3);
  const queueOwnerName = await queueOwnerNames(busiest, session);

  return (
    <>
      <PageHeader title={o.title} subtitle={o.subtitle} />
      <StatGrid>
        <Stat label={o.stats.appointmentsToday} value={overview.appointmentsToday} icon={<CalendarIcon />} />
        <Stat label={o.stats.patientsWaiting} value={overview.patientsWaiting} icon={<QueueIcon />} />
        <Stat label={o.stats.activeDoctors} value={overview.activeDoctors} icon={<StethoscopeIcon />} />
        <Stat label={o.stats.cancellations} value={overview.cancellationsToday} icon={<XIcon />} />
        <Stat label={o.stats.avgWait} value={fill(t.common.minutes, { n: overview.averageWaitMinutes })} icon={<ClockIcon />} />
      </StatGrid>
      <section className="space-y-3">
        <SectionTitle action={<Button asChild variant="outline" size="sm"><Link href={`/${locale}/admin/queues`}>{o.openBoard}</Link></Button>}>
          {o.queuesNow}
        </SectionTitle>
        <div className="grid gap-3 md:grid-cols-3">
          {busiest.map((q) => <QueueSummary key={queueKey(q)} queue={q} name={queueOwnerName(q)} locale={locale} t={t.admin.queues} />)}
        </div>
      </section>
    </>
  );
}
