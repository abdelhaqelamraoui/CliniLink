import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { Appointment } from "@/lib/api/types";
import { formatDate, formatTime, initials } from "@/lib/format";
import { Badge } from "@/components/ui/badge";
import { PersonAvatar } from "../common/person-avatar";
import { appointmentTone } from "../common/status";
import { ClockIcon, MapPinIcon } from "../icons";

/** Doctor, date, place and status of one appointment. */
export function AppointmentSummary({ a, locale, t }: {
  a: Appointment;
  locale: Locale;
  t: Pick<Dictionary, "specialties" | "appointmentStatus">;
}) {
  return (
    <div className="flex min-w-0 items-start gap-3">
      <PersonAvatar initials={initials(a.doctorName)} size="lg" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-medium">{a.doctorName}</p>
          <Badge variant={appointmentTone[a.status]}>{t.appointmentStatus[a.status]}</Badge>
        </div>
        <p className="text-ui text-fg-3">{t.specialties[a.specialty]}</p>
        <p className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-ui text-fg-2">
          <span className="inline-flex items-center gap-1.5">
            <ClockIcon className="size-3.5 text-fg-4" />
            {formatDate(locale, a.start)} · <span dir="ltr" className="tabular-nums">{formatTime(a.start)}</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <MapPinIcon className="size-3.5 text-fg-4" />
            {a.facilityName}
          </span>
        </p>
      </div>
    </div>
  );
}
