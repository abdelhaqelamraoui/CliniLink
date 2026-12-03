import { QueueSummary } from "@/components/admin/queue-summary";
import { CalendarIcon, ClockIcon, QueueIcon, StethoscopeIcon, XIcon } from "@/components/icons";
import { ButtonLink, Notice, PageHeader, Stat } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getOverview } from "@/lib/api/admin";
import { listQueues } from "@/lib/api/queues";
import { fill } from "@/lib/format";
import { queueOwnerName } from "@/lib/names";
import { requireSession } from "@/lib/session";

export default async function AdminOverview() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), requireSession("/admin")]);
  const [overview, queues] = await Promise.all([getOverview(session), listQueues(session)]);
  const o = t.admin.overview;
  const busiest = [...queues].sort((a, b) => b.waiting_count - a.waiting_count).slice(0, 3);

  return (
    <>
      <PageHeader title={o.title} subtitle={o.subtitle} />
      {session.user.role === "STAFF" && <Notice tone="sky">{t.admin.queues.scoped}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Stat label={o.stats.appointmentsToday} value={overview.appointmentsToday} icon={<CalendarIcon className="size-6" />} />
        <Stat label={o.stats.patientsWaiting} value={queues.reduce((n, q) => n + q.waiting_count, 0)} icon={<QueueIcon className="size-6" />} tone="amber" />
        <Stat label={o.stats.activeDoctors} value={overview.activeDoctors} icon={<StethoscopeIcon className="size-6" />} tone="sky" />
        <Stat label={o.stats.cancellations} value={overview.cancellationsToday} icon={<XIcon className="size-6" />} tone="rose" />
        <Stat label={o.stats.avgWait} value={fill(t.common.minutes, { n: overview.averageWaitMinutes })} icon={<ClockIcon className="size-6" />} tone="emerald" />
      </div>
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">{o.queuesNow}</h2>
          <ButtonLink href={`/${locale}/admin/queues`} variant="secondary" size="sm">{o.openBoard}</ButtonLink>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {busiest.map((q) => <QueueSummary key={q.queue_id} queue={q} name={queueOwnerName(q)} locale={locale} t={t.admin.queues} />)}
        </div>
      </section>
    </>
  );
}
