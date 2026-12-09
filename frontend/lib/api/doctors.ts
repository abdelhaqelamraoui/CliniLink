/**
 * Doctor & Availability Service (doctor-availability-service), through the API gateway: doctor
 * profiles and facilities. Resources still come from queue-resource-service (mock for now).
 *
 * Reads are public. Calls that change data need a token: on the server pass the session; in the
 * browser /api/gateway adds it.
 */
import { apiFetch, ApiError, mock, mockError } from "./client";
import { resources } from "./mock-data";
import type { Doctor, DoctorSearch, Facility, Resource, ResourceStatus } from "./types";
import type { Session } from "../session";

function query(search: DoctorSearch): string {
  const q = new URLSearchParams();
  if (search.query?.trim()) q.set("query", search.query.trim());
  if (search.specialty) q.set("specialty", search.specialty);
  if (search.city) q.set("city", search.city);
  if (search.maxPrice !== undefined) q.set("maxPrice", String(search.maxPrice));
  if (search.minRating !== undefined) q.set("minRating", String(search.minRating));
  const s = q.toString();
  return s ? `?${s}` : "";
}

/** Active doctors matching the filters (name or facility, specialty, city, price, rating). */
export async function searchDoctors(search: DoctorSearch = {}): Promise<Doctor[]> {
  return apiFetch<Doctor[]>(`/doctors${query(search)}`);
}

/** Back-office list, inactive doctors included (STAFF, ADMIN, SUPER_ADMIN). */
export async function listAllDoctors(session?: Session): Promise<Doctor[]> {
  return apiFetch<Doctor[]>("/doctors?includeInactive=true&limit=200", { token: session?.accessToken });
}

/**
 * One doctor, or null if unknown. Inactive doctors are visible only to themselves and staff,
 * so pass the session to see them.
 */
export async function getDoctor(id: string, session?: Session): Promise<Doctor | null> {
  try {
    return await apiFetch<Doctor>(`/doctors/${id}`, { token: session?.accessToken });
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) return null;
    throw e;
  }
}

/** ADMIN and SUPER_ADMIN only. */
export async function setDoctorActive(id: string, active: boolean, session?: Session): Promise<Doctor> {
  return apiFetch<Doctor>(`/doctors/${id}`, { method: "PATCH", body: { active }, token: session?.accessToken });
}

export async function listFacilities(): Promise<Facility[]> {
  return apiFetch<Facility[]>("/facilities");
}

/** TODO(api): apiFetch<Resource[]>(`/resources?facility_id=${facilityId}`) or `/resources` for all (queue-resource-service; /facilities/... goes to doctor-availability-service) */
export async function listResources(facilityId?: string): Promise<Resource[]> {
  return mock(resources.filter((r) => !facilityId || r.facilityId === facilityId));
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

/** TODO(api): apiFetch<Resource>(`/resources/${id}`, { method: "PATCH", body: input, token }) */
export async function updateResource(current: Resource, input: Partial<Omit<Resource, "id">>): Promise<Resource> {
  return mock({ ...current, ...input });
}

/** TODO(api): apiFetch<void>(`/resources/${id}`, { method: "DELETE", token }) */
export async function deleteResource(id: string): Promise<void> {
  await mock(id);
}

/** Cities that have at least one active doctor, for the search filter. */
export async function listCities(): Promise<string[]> {
  return apiFetch<string[]>("/doctors/cities");
}
