import { QueueSummary } from "@/components/admin/queue-summary";
import { Card, EmptyState, Notice, PageHeader } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listQueues } from "@/lib/api/queues";
import { formatDate } from "@/lib/format";
import { queueOwnerName } from "@/lib/names";
import { requireSession } from "@/lib/session";

export default async function QueuesBoard() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), requireSession("/admin")]);
  const queues = await listQueues(session);
  const q = t.admin.queues;
  const groups = [
    { title: q.doctorQueues, items: queues.filter((x) => x.type === "DOCTOR") },
    { title: q.resourceQueues, items: queues.filter((x) => x.type === "RESOURCE") },
  ];
  const date = queues[0]?.date;

  return (
    <>
      <PageHeader title={q.title} subtitle={date ? `${formatDate(locale, date, "long")} · ${q.subtitle}` : q.subtitle} />
      {session.user.role === "STAFF" && <Notice tone="sky">{t.admin.queues.scoped}</Notice>}
      {queues.length === 0 && <Card><EmptyState title={q.empty} /></Card>}
      {groups.filter((g) => g.items.length > 0).map((g) => (
        <section key={g.title} className="space-y-4">
          <h2 className="text-lg font-semibold text-slate-900">{g.title}</h2>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {g.items.map((x) => <QueueSummary key={x.queue_id} queue={x} name={queueOwnerName(x)} locale={locale} t={q} />)}
          </div>
        </section>
      ))}
    </>
  );
}
