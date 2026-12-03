import { ResourcesTable } from "@/components/admin/resources-table";
import { BuildingIcon, MapPinIcon } from "@/components/icons";
import { Badge, Card, Notice, PageHeader } from "@/components/ui";
import { getDictionary } from "@/i18n/get-dictionary";
import { can } from "@/lib/access";
import { listFacilities, listResources } from "@/lib/api/doctors";
import { requireSession } from "@/lib/session";

export default async function FacilitiesPage() {
  const [t, session] = await Promise.all([getDictionary(), requireSession("/admin/facilities")]);
  const [facilities, resources] = await Promise.all([listFacilities(session), listResources(session)]);
  const role = session.user.role;
  const f = t.admin.facilities;
  return (
    <>
      <PageHeader title={f.title} subtitle={f.subtitle} />
      {role === "STAFF" && <Notice tone="sky">{t.admin.queues.scoped}</Notice>}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-slate-900">{f.facilities}</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {facilities.map((x) => (
            <Card key={x.id} className="p-5">
              <span className="grid size-10 place-items-center rounded-xl bg-blue-50 text-blue-700"><BuildingIcon className="size-5" /></span>
              <p className="mt-3 font-semibold text-slate-900">{x.name}</p>
              <Badge tone="blue" className="mt-1">{t.facilityType[x.type]}</Badge>
              <p className="mt-3 flex items-start gap-1.5 text-sm text-slate-600"><MapPinIcon className="mt-0.5 size-4 shrink-0 text-slate-400" />{x.address}</p>
            </Card>
          ))}
        </div>
      </section>
      <ResourcesTable initial={resources} facilities={facilities} canCreate={can(role, "resources:create")}
        t={{ facilities: f, resourceType: t.resourceType, resourceStatus: t.resourceStatus, common: t.common }} />
    </>
  );
}
