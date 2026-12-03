import { AbsencesEditor, PriceForm, WorkingHoursForm } from "@/components/doctor/schedule-forms";
import { PageHeader } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getWorkingHours, listAbsences } from "@/lib/api/availability";
import { getDoctor } from "@/lib/api/doctors";
import { requireSession } from "@/lib/session";

export default async function SchedulePage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), requireSession("/doctor")]);
  const id = session.user.id;
  const [hours, absences, doctor] = await Promise.all([getWorkingHours(id), listAbsences(id), getDoctor(id)]);
  const text = { schedule: t.doctor.schedule, weekdays: t.weekdays, common: t.common };
  return (
    <>
      <PageHeader title={t.doctor.schedule.title} subtitle={t.doctor.schedule.subtitle} />
      <div className="grid gap-6 lg:grid-cols-2">
        <WorkingHoursForm doctorId={id} initial={hours} t={text} />
        <div className="space-y-6">
          <PriceForm doctorId={id} initial={doctor?.price ?? 0} t={text} />
          <AbsencesEditor doctorId={id} initial={absences} locale={locale} t={text} />
        </div>
      </div>
    </>
  );
}
