import { PatientQueue } from "@/components/queue/patient-queue";
import { QueueIcon } from "@/components/icons";
import { ButtonLink, Card, EmptyState, PageHeader } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { doctorName, resources } from "@/lib/api/mock-data";
import { getDoctorQueue, getMyQueues, getResourceQueue } from "@/lib/api/queues";
import { formatDate } from "@/lib/format";
import { requireSession } from "@/lib/session";

export default async function MyQueuePage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), requireSession("/patient")]);
  const mine = await getMyQueues(session);
  // TODO(api): doctor and resource names come from the Doctor & Facility Service (getDoctor / listResources).
  const queues = await Promise.all(
    mine.map(async (m) => ({
      mine: m,
      snapshot: m.doctor_id ? await getDoctorQueue(session, m.doctor_id, m.date) : await getResourceQueue(session, m.resource_id!, m.date),
      title: m.doctor_id ? doctorName(m.doctor_id) : resources.find((r) => r.id === m.resource_id)?.name ?? "",
    })),
  );
  const q = t.patient.queue;

  return (
    <>
      <PageHeader title={q.title} subtitle={q.subtitle} />
      {queues.length === 0 ? (
        <Card>
          <EmptyState icon={<QueueIcon className="size-6" />} title={q.empty}
            action={<ButtonLink href={`/${locale}/patient/appointments`} size="sm" variant="secondary">{t.shell.nav.patient.appointments}</ButtonLink>} />
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {queues.map(({ mine: m, snapshot, title }) => (
            <PatientQueue key={m.queue_id} title={`${title} · ${formatDate(locale, m.date)}`} initial={snapshot} myEntryId={m.entry.entry_id}
              locale={locale} t={{ queue: q, entryStatus: t.entryStatus, live: t.screen.live }} />
          ))}
        </div>
      )}
    </>
  );
}
