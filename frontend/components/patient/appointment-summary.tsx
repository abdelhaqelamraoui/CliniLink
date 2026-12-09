import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { Appointment, AppointmentStatus } from "@/lib/api/types";
import { formatDate, formatTime, initials } from "@/lib/format";
import { Avatar, Badge, type Tone } from "../ui";
import { ClockIcon, MapPinIcon } from "../icons";

export const statusTone: Record<AppointmentStatus, Tone> = {
  CONFIRMED: "teal",
  CHECKED_IN: "sky",
  COMPLETED: "emerald",
  CANCELLED: "rose",
  AUTO_CANCELLED_LATE: "rose",
  CANCELLED_DOCTOR_ABSENT: "rose",
  NO_SHOW: "amber",
  EXPIRED: "slate",
};

/** Doctor, date, place and status of one appointment. */
export function AppointmentSummary({ a, locale, t }: {
  a: Appointment;
  locale: Locale;
  t: Pick<Dictionary, "specialties" | "appointmentStatus">;
}) {
  return (
    <div className="flex min-w-0 items-start gap-4">
      <Avatar initials={initials(a.doctorName)} className="size-12 text-base" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-semibold text-slate-900">{a.doctorName}</p>
          <Badge tone={statusTone[a.status]}>{t.appointmentStatus[a.status]}</Badge>
        </div>
        <p className="text-sm text-slate-500">{t.specialties[a.specialty]}</p>
        <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-700">
          <span className="inline-flex items-center gap-1.5">
            <ClockIcon className="size-4 text-slate-400" />
            {formatDate(locale, a.start)} · <span dir="ltr">{formatTime(a.start)}</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <MapPinIcon className="size-4 text-slate-400" />
            {a.facilityName}
          </span>
        </p>
      </div>
    </div>
  );
}
