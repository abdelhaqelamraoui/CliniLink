import { queueKey } from "@/components/admin/queue-summary";
import { QueuesBoard, type QueueRow } from "@/components/admin/queues-board";
import { PageHeader } from "@/components/common/page-header";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listQueues } from "@/lib/api/queues";
import { formatDate } from "@/lib/format";
import { queueOwnerNames } from "@/lib/names";
import { getSession } from "@/lib/auth/session";

export default async function QueuesPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  const queues = await listQueues(session);
  const queueOwnerName = await queueOwnerNames(queues, session);
  const q = t.admin.queues;
  const date = queues[0]?.date;

  const rows: QueueRow[] = queues.map((x) => {
    const serving = x.current[0];
    return {
      key: queueKey(x),
      type: x.type,
      name: queueOwnerName(x),
      queueId: x.queue_id,
      ownerId: (x.doctor_id ?? x.resource_id) as string,
      waiting: x.waiting_count,
      serving: serving ? { name: serving.patient_name ?? `#${serving.entry_id.slice(-4)}`, time: serving.scheduled_start } : null,
      nextTime: x.waiting[0]?.scheduled_start ?? null,
    };
  });

  return (
    <>
      <PageHeader title={q.title} subtitle={date ? `${formatDate(locale, date, "long")} · ${q.subtitle}` : q.subtitle} />
      <QueuesBoard rows={rows} locale={locale} t={q} />
    </>
  );
}
