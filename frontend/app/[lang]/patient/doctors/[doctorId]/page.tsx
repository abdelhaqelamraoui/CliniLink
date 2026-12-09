import Link from "next/link";
import { BookingPanel } from "@/components/patient/booking-panel";
import { GlobeIcon, MapPinIcon } from "@/components/icons";
import { Avatar, Card, EmptyState, Stars } from "@/components/ui";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getSlots } from "@/lib/api/availability";
import { getDoctor } from "@/lib/api/doctors";
import { fill, formatPrice, formatRating, initials } from "@/lib/format";
import { getSession } from "@/lib/auth/session";
import { clientSession } from "@/lib/session";

// Doctors come from the API, not from a fixed list.
export const dynamicParams = true;

export default async function DoctorPage({ params }: PageProps<"/[lang]/patient/doctors/[doctorId]">) {
  const { doctorId } = await params;
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("patient")]);
  const [doctor, slots] = await Promise.all([getDoctor(doctorId), getSlots(doctorId, 7)]);
  const d = t.patient.doctor;
  const back = (
    <Link href={`/${locale}/patient/doctors`} className="inline-flex text-sm font-semibold text-teal-700 hover:text-teal-900">
      <span className="rtl:-scale-x-100">←</span>&nbsp;{d.backToSearch}
    </Link>
  );

  if (!doctor) {
    return <>{back}<Card><EmptyState title={d.notFoundDoctor} /></Card></>;
  }
  const name = `Dr. ${doctor.firstName} ${doctor.lastName}`;
  const languageNames = new Intl.DisplayNames([locale], { type: "language" });

  return (
    <>
      {back}
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-2">
          <Card className="p-6">
            <div className="flex items-center gap-4">
              <Avatar initials={initials(name)} className="size-16 text-xl" />
              <div>
                <h1 className="text-xl font-semibold text-slate-900">{name}</h1>
                <p className="text-teal-700">{t.specialties[doctor.specialty]}</p>
                <p className="mt-1 flex items-center gap-1.5 text-sm text-slate-600">
                  <Stars value={doctor.rating} />
                  <span className="font-medium">{formatRating(locale, doctor.rating)}</span>
                  <span className="text-slate-400">({fill(t.common.reviews, { n: doctor.ratingCount })})</span>
                </p>
              </div>
            </div>
            <dl className="mt-6 space-y-4 text-sm">
              <div>
                <dt className="font-medium text-slate-500">{d.about}</dt>
                {/* TODO(api): bios come in the doctor's language; translate or store per locale. */}
                <dd className="mt-1 text-slate-800" lang="en">{doctor.bio}</dd>
              </div>
              <div>
                <dt className="font-medium text-slate-500">{d.location}</dt>
                <dd className="mt-1 flex items-start gap-2 text-slate-800"><MapPinIcon className="mt-0.5 size-4 shrink-0 text-slate-400" />{doctor.facilityName}<br />{doctor.address}</dd>
              </div>
              <div>
                <dt className="font-medium text-slate-500">{d.languages}</dt>
                <dd className="mt-1 flex items-center gap-2 text-slate-800"><GlobeIcon className="size-4 text-slate-400" />{doctor.languages.map((l) => languageNames.of(l)).join(" · ")}</dd>
              </div>
              <div className="flex items-center justify-between rounded-xl bg-slate-50 px-4 py-3">
                <dt className="font-medium text-slate-600">{d.price}</dt>
                <dd className="text-lg font-bold text-slate-900">{formatPrice(locale, doctor.price)}</dd>
              </div>
            </dl>
          </Card>
        </div>
        <div className="lg:col-span-3">
          <BookingPanel doctor={doctor} slots={slots} session={clientSession(session)} locale={locale} t={{ doctor: d, common: t.common }} />
        </div>
      </div>
    </>
  );
}
