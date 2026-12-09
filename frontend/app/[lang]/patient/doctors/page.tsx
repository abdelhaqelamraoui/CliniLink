import { DoctorSearch } from "@/components/patient/doctor-search";
import { PageHeader } from "@/components/common/page-header";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { SEARCH_PAGE_SIZE, listCities, searchDoctors } from "@/lib/api/doctors";

export default async function DoctorsPage() {
  const [locale, t] = await Promise.all([getLocale(), getDictionary()]);
  const [doctors, cities] = await Promise.all([searchDoctors({ limit: SEARCH_PAGE_SIZE }), listCities()]);
  return (
    <>
      <PageHeader title={t.patient.search.title} subtitle={t.patient.search.subtitle} />
      <DoctorSearch doctors={doctors} cities={cities} locale={locale} t={{ specialties: t.specialties, common: t.common, search: t.patient.search }} />
    </>
  );
}
