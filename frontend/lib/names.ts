/**
 * Display names for queue owners. Queues only carry ids: doctor names come from
 * doctor-availability-service, resource names from listResources() (still mock data, as
 * queue-resource-service has no /resources endpoint yet).
 */
import { getDoctor, listResources } from "./api/doctors";
import type { Doctor, QueueSnapshot } from "./api/types";
import type { Session } from "./session";

type Owner = Pick<QueueSnapshot, "doctor_id" | "resource_id">;

export const doctorTitle = (d: Pick<Doctor, "firstName" | "lastName">) => `Dr. ${d.firstName} ${d.lastName}`;

/**
 * Looks up the names of all `owners` at once (one call per doctor, in parallel) and returns a
 * function that names any of them: "" for an owner that cannot be found. Pass the session so
 * staff also see inactive doctors.
 */
export async function queueOwnerNames(owners: Owner[], session?: Session): Promise<(owner: Owner) => string> {
  const doctorIds = [...new Set(owners.map((o) => o.doctor_id).filter((id): id is string => !!id))];
  const [doctors, resources] = await Promise.all([
    Promise.all(doctorIds.map((id) => getDoctor(id, session).catch(() => null))),
    owners.some((o) => o.resource_id) ? listResources() : Promise.resolve([]),
  ]);
  const names = new Map<string, string>();
  for (const d of doctors) if (d) names.set(d.id, doctorTitle(d));
  for (const r of resources) names.set(r.id, r.name);
  return (owner) => names.get(owner.doctor_id ?? owner.resource_id ?? "") ?? "";
}
