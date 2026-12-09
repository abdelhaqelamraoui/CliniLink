import { PatientQueue } from "@/components/queue/patient-queue";
import { QueueIcon } from "@/components/icons";
import Link from "next/link";
import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getDoctorQueue, getMyQueues, getResourceQueue } from "@/lib/api/queues";
import { formatDate } from "@/lib/format";
import { getSession } from "@/lib/auth/session";
import { queueOwnerNames } from "@/lib/names";

export default async function MyQueuePage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("patient")]);
  const mine = await getMyQueues(session);
  const ownerName = await queueOwnerNames(mine, session);
  const queues = await Promise.all(
    mine.map(async (m) => ({
      mine: m,
      snapshot: m.doctor_id ? await getDoctorQueue(session, m.doctor_id, m.date) : await getResourceQueue(session, m.resource_id!, m.date),
      title: ownerName(m),
    })),
  );
  const q = t.patient.queue;

  return (
    <>
      <PageHeader title={q.title} subtitle={q.subtitle} />
      {queues.length === 0 ? (
        <Card>
          <EmptyState icon={<QueueIcon />} title={q.empty}
            action={<Button asChild size="sm" variant="outline"><Link href={`/${locale}/patient/appointments`}>{t.shell.nav.patient.appointments}</Link></Button>} />
        </Card>
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          {queues.map(({ mine: m, snapshot, title }) => (
            <PatientQueue key={m.queue_id} title={`${title} · ${formatDate(locale, m.date)}`} initial={snapshot} myEntryId={m.entry.entry_id}
              locale={locale} t={{ queue: q, entryStatus: t.entryStatus, live: t.screen.live }} />
          ))}
        </div>
      )}
    </>
  );
}
