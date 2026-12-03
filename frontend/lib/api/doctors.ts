/** Doctor & Facility Service: doctor profiles, facilities and resources. */
import { mock, mockError } from "./client";
import { doctors, facilities, resources } from "./mock-data";
import type { Doctor, DoctorSearch, Facility, Resource, ResourceStatus } from "./types";
import type { Session } from "../user";

/** Facilities a back-office user may manage: all, or a staff member's own (MS1 staff assignment). */
const scopeOf = (session: Session) => (session.user.role === "STAFF" ? session.user.facilityIds ?? [] : null);

/**
 * TODO(api): apiFetch<Page<Doctor>>(`/doctors?${new URLSearchParams(search)}`)
 * The search page filters on the client for now; move the filters to the query string then.
 */
export async function searchDoctors(search: DoctorSearch = {}): Promise<Doctor[]> {
  const q = search.query?.trim().toLowerCase();
  return mock(
    doctors().filter(
      (d) =>
        d.active &&
        (!q || `${d.firstName} ${d.lastName} ${d.facilityName}`.toLowerCase().includes(q)) &&
        (!search.specialty || d.specialty === search.specialty) &&
        (!search.city || d.city === search.city) &&
        (search.maxPrice === undefined || d.price <= search.maxPrice) &&
        (search.minRating === undefined || d.rating >= search.minRating),
    ),
  );
}

/** TODO(api): apiFetch<Doctor[]>("/doctors?include=inactive", { token }) — back-office list */
export async function listAllDoctors(): Promise<Doctor[]> {
  return mock(doctors());
}

/** TODO(api): apiFetch<Doctor>(`/doctors/${id}`) */
export async function getDoctor(id: string): Promise<Doctor | null> {
  return mock(doctors().find((d) => d.id === id) ?? null);
}

/** TODO(api): apiFetch<Doctor>(`/doctors/${id}`, { method: "PATCH", body: { active }, token }) */
export async function setDoctorActive(id: string, active: boolean): Promise<Doctor> {
  const d = doctors().find((x) => x.id === id);
  return d ? mock({ ...d, active }) : mockError(404, "DOCTOR_NOT_FOUND", "Unknown doctor.");
}

/** TODO(api): apiFetch<Facility[]>("/facilities", { token }) — the service limits staff to their facilities */
export async function listFacilities(session: Session): Promise<Facility[]> {
  const scope = scopeOf(session);
  return mock(facilities.filter((f) => !scope || scope.includes(f.id)));
}

/** TODO(api): apiFetch<Resource[]>("/resources", { token }) — the service limits staff to their facilities */
export async function listResources(session: Session): Promise<Resource[]> {
  const scope = scopeOf(session);
  return mock(resources.filter((r) => !scope || scope.includes(r.facilityId)));
}

/** TODO(api): apiFetch<Resource>(`/resources/${id}`, { method: "PATCH", body: { status }, token }) */
export async function setResourceStatus(id: string, status: ResourceStatus): Promise<Resource> {
  const r = resources.find((x) => x.id === id);
  return r ? mock({ ...r, status }) : mockError(404, "RESOURCE_NOT_FOUND", "Unknown resource.");
}

/** TODO(api): apiFetch<Resource>("/resources", { method: "POST", body: input, token }) */
export async function createResource(input: Omit<Resource, "id" | "status">): Promise<Resource> {
  return mock({ ...input, id: crypto.randomUUID(), status: "AVAILABLE" as const });
}

/** Cities that have at least one doctor, for the search filter. */
export async function listCities(): Promise<string[]> {
  // TODO(api): apiFetch<string[]>("/doctors/cities") or derive from listFacilities()
  return mock([...new Set(facilities.map((f) => f.city))].sort());
}
