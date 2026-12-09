import Link from "next/link";
import { BookingPanel } from "@/components/patient/booking-panel";
import { ArrowIcon, GlobeIcon, MapPinIcon } from "@/components/icons";
import { EmptyState } from "@/components/common/empty-state";
import { PersonAvatar } from "@/components/common/person-avatar";
import { Stars } from "@/components/common/stars";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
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
    <Button asChild variant="ghost" size="sm" className="-ms-2 text-fg-2">
      <Link href={`/${locale}/patient/doctors`}><ArrowIcon className="rotate-180 rtl:rotate-0" />{d.backToSearch}</Link>
    </Button>
  );

  if (!doctor) {
    return <>{back}<Card><EmptyState title={d.notFoundDoctor} /></Card></>;
  }
  const name = `Dr. ${doctor.firstName} ${doctor.lastName}`;
  const languageNames = new Intl.DisplayNames([locale], { type: "language" });

  return (
    <>
      {back}
      <div className="grid items-start gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <div className="flex items-center gap-3.5 border-b p-4">
            <PersonAvatar initials={initials(name)} size="xl" />
            <div className="min-w-0">
              <h1 className="text-xl font-semibold tracking-[-0.02em]">{name}</h1>
              <p className="text-primary">{t.specialties[doctor.specialty]}</p>
              <p className="mt-1 flex items-center gap-1.5 text-ui text-fg-2">
                <Stars value={doctor.rating} />
                <span className="font-medium tabular-nums">{formatRating(locale, doctor.rating)}</span>
                <span className="text-fg-4">({fill(t.common.reviews, { n: doctor.ratingCount })})</span>
              </p>
            </div>
          </div>
          <dl className="flex flex-col gap-4 p-4">
            <div>
              <dt className="text-2xs font-semibold tracking-[0.06em] text-fg-3 uppercase">{d.about}</dt>
              {/* TODO(api): bios come in the doctor's language; translate or store per locale. */}
              <dd className="mt-1 text-fg-2" lang="en">{doctor.bio}</dd>
            </div>
            <div>
              <dt className="text-2xs font-semibold tracking-[0.06em] text-fg-3 uppercase">{d.location}</dt>
              <dd className="mt-1 flex items-start gap-2"><MapPinIcon className="mt-0.5 size-3.5 shrink-0 text-fg-4" /><span>{doctor.facilityName}<br /><span className="text-fg-2">{doctor.address}</span></span></dd>
            </div>
            <div>
              <dt className="text-2xs font-semibold tracking-[0.06em] text-fg-3 uppercase">{d.languages}</dt>
              <dd className="mt-1 flex items-center gap-2"><GlobeIcon className="size-3.5 text-fg-4" />{doctor.languages.map((l) => languageNames.of(l)).join(" · ")}</dd>
            </div>
            <div className="flex items-center justify-between rounded-md border bg-sunken px-3 py-2.5">
              <dt className="font-medium text-fg-2">{d.price}</dt>
              <dd className="text-lg font-semibold tabular-nums">{formatPrice(locale, doctor.price)}</dd>
            </div>
          </dl>
        </Card>
        <div className="lg:col-span-3">
          <BookingPanel doctor={doctor} slots={slots} session={clientSession(session)} locale={locale} t={{ doctor: d, common: t.common }} />
        </div>
      </div>
    </>
  );
}
