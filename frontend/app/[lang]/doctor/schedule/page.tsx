import { AbsencesEditor, PriceForm, WorkingHoursForm } from "@/components/doctor/schedule-forms";
import { PageHeader } from "@/components/common/page-header";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getWorkingHours, listAbsences } from "@/lib/api/availability";
import { getDoctor } from "@/lib/api/doctors";
import { getSession } from "@/lib/auth/session";

export default async function SchedulePage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("doctor")]);
  const id = session.user.id;
  const [hours, absences, doctor] = await Promise.all([getWorkingHours(id, session), listAbsences(id, session), getDoctor(id, session)]);
  const text = { schedule: t.doctor.schedule, weekdays: t.weekdays, common: t.common };
  return (
    <>
      <PageHeader title={t.doctor.schedule.title} subtitle={t.doctor.schedule.subtitle} />
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <WorkingHoursForm doctorId={id} initial={hours} t={text} />
        <div className="space-y-4">
          <PriceForm doctorId={id} initial={doctor?.price ?? 0} t={text} />
          <AbsencesEditor doctorId={id} initial={absences} locale={locale} t={text} />
        </div>
      </div>
    </>
  );
}
