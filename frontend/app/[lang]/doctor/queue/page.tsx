import { QueueManager } from "@/components/queue/queue-manager";
import { PageHeader } from "@/components/common/page-header";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getDoctorQueue } from "@/lib/api/queues";
import { formatDate } from "@/lib/format";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

export default async function DoctorQueuePage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("doctor")]);
  const queue = await getDoctorQueue(session, session.user.id);
  const q = t.doctor.queue;
  return (
    <>
      <PageHeader title={q.title} subtitle={`${formatDate(locale, queue.date, "long")} · ${q.subtitle}`} />
      <QueueManager initial={queue} session={clientSession(session)} screenHref={`/${locale}/screen/doctors/${session.user.id}`}
        t={{ queue: q, entryStatus: t.entryStatus, errors: t.common.errors }} />
    </>
  );
}
