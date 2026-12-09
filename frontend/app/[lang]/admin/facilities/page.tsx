import { ResourcesTable } from "@/components/admin/resources-table";
import { BuildingIcon, MapPinIcon } from "@/components/icons";
import { PageHeader, SectionTitle } from "@/components/common/page-header";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { getSession } from "@/lib/auth/session";
import { listFacilities, listResources } from "@/lib/api/doctors";

export default async function FacilitiesPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("admin")]);
  const [facilities, resources] = await Promise.all([listFacilities(), listResources()]);
  const f = t.admin.facilities;
  return (
    <>
      <PageHeader title={f.title} subtitle={f.subtitle} />
      <section className="space-y-3">
        <SectionTitle>{f.facilities}</SectionTitle>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {facilities.map((x) => (
            <Card key={x.id} className="gap-2.5 p-3.5">
              <div className="flex items-center gap-2.5">
                <span className="grid size-7 shrink-0 place-items-center rounded-md bg-[color-mix(in_srgb,var(--blue)_10%,transparent)] text-info"><BuildingIcon className="size-4" /></span>
                <p className="min-w-0 truncate font-medium">{x.name}</p>
              </div>
              <Badge variant="blue">{t.facilityType[x.type]}</Badge>
              <p className="flex items-start gap-1.5 border-t border-divider pt-2.5 text-ui text-fg-2"><MapPinIcon className="mt-0.5 size-3.5 shrink-0 text-fg-4" />{x.address}</p>
            </Card>
          ))}
        </div>
      </section>
      <ResourcesTable initial={resources} facilities={facilities} role={session.user.role} locale={locale}
        t={{ facilities: f, resourceType: t.resourceType, resourceStatus: t.resourceStatus, common: t.common }} />
    </>
  );
}
