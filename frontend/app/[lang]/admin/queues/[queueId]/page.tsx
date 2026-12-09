import Link from "next/link";
import { notFound } from "next/navigation";
import { QueueManager } from "@/components/queue/queue-manager";
import { PageHeader } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listQueues } from "@/lib/api/queues";
import { formatDate } from "@/lib/format";
import { queueOwnerNames } from "@/lib/names";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

export const dynamicParams = true;

export default async function ManageQueuePage({ params }: PageProps<"/[lang]/admin/queues/[queueId]">) {
  const { queueId } = await params;
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  // TODO(api): the board links with the queue's key; call getDoctorQueue / getResourceQueue directly.
  const queue = (await listQueues(session)).find((q) => q.queue_id === queueId);
  if (!queue) notFound();
  const owner = queue.doctor_id ?? queue.resource_id;
  const queueOwnerName = await queueOwnerNames([queue], session);

  return (
    <>
      <Link href={`/${locale}/admin/queues`} className="inline-flex text-sm font-semibold text-teal-700 hover:text-teal-900">
        <span className="rtl:-scale-x-100">←</span>&nbsp;{t.admin.queues.title}
      </Link>
      <PageHeader title={queueOwnerName(queue)} subtitle={formatDate(locale, queue.date, "long")} />
      <QueueManager initial={queue} session={clientSession(session)}
        screenHref={`/${locale}/screen/${queue.type === "DOCTOR" ? "doctors" : "resources"}/${owner}`}
        t={{ queue: t.doctor.queue, entryStatus: t.entryStatus, errors: t.common.errors }} />
    </>
  );
}
