import { QueueSummary, queueKey } from "@/components/admin/queue-summary";
import { Card, EmptyState, PageHeader } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listQueues } from "@/lib/api/queues";
import { formatDate } from "@/lib/format";
import { queueOwnerNames } from "@/lib/names";
import { getSession } from "@/lib/auth/session";

export default async function QueuesBoard() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  const queues = await listQueues(session);
  const queueOwnerName = await queueOwnerNames(queues, session);
  const q = t.admin.queues;
  const groups = [
    { title: q.doctorQueues, items: queues.filter((x) => x.type === "DOCTOR") },
    { title: q.resourceQueues, items: queues.filter((x) => x.type === "RESOURCE") },
  ];
  const date = queues[0]?.date;

  return (
    <>
      <PageHeader title={q.title} subtitle={date ? `${formatDate(locale, date, "long")} · ${q.subtitle}` : q.subtitle} />
      {queues.length === 0 && <Card><EmptyState title={q.empty} /></Card>}
      {groups.filter((g) => g.items.length > 0).map((g) => (
        <section key={g.title} className="space-y-4">
          <h2 className="text-lg font-semibold text-slate-900">{g.title}</h2>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {g.items.map((x) => <QueueSummary key={queueKey(x)} queue={x} name={queueOwnerName(x)} locale={locale} t={q} />)}
          </div>
        </section>
      ))}
    </>
  );
}
