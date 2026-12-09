/**
 * Doctor & Availability Service (doctor-availability-service), through the API gateway: doctor
 * profiles and facilities. Resources (rooms, equipment, labs) come from queue-resource-service.
 *
 * Reads are public. Calls that change data need a token: on the server pass the session; in the
 * browser /api/gateway adds it.
 */
import { apiFetch, ApiError } from "./client";
import type { Doctor, DoctorSearch, Facility, Resource, ResourceStatus, SpecialtyCode } from "./types";
import type { Session } from "../session";

function query(search: DoctorSearch): string {
  const q = new URLSearchParams();
  if (search.query?.trim()) q.set("query", search.query.trim());
  if (search.specialty) q.set("specialty", search.specialty);
  if (search.city) q.set("city", search.city);
  if (search.maxPrice !== undefined) q.set("maxPrice", String(search.maxPrice));
  if (search.minRating !== undefined) q.set("minRating", String(search.minRating));
  if (search.limit !== undefined) q.set("limit", String(search.limit));
  if (search.offset) q.set("offset", String(search.offset));
  const s = q.toString();
  return s ? `?${s}` : "";
}

/** Results per page of the patients' doctor search. */
export const SEARCH_PAGE_SIZE = 20;

/** Active doctors matching the filters (name or facility, specialty, city, price, rating), one page at a time. */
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

export interface NewDoctorProfile {
  /** The doctor's account id in user-auth-service (an account with the DOCTOR role). */
  id: string;
  firstName: string;
  lastName: string;
  specialty: SpecialtyCode;
  facilityId: string;
  price: number;
  languages: string[];
  bio: string;
}

/** ADMIN and SUPER_ADMIN. 409 DOCTOR_ALREADY_EXISTS if the account already has a profile. */
export async function createDoctor(input: NewDoctorProfile): Promise<Doctor> {
  return apiFetch<Doctor>("/doctors", { method: "POST", body: input });
}

/** ADMIN and SUPER_ADMIN only. */
export async function setDoctorActive(id: string, active: boolean, session?: Session): Promise<Doctor> {
  return apiFetch<Doctor>(`/doctors/${id}`, { method: "PATCH", body: { active }, token: session?.accessToken });
}

export async function listFacilities(): Promise<Facility[]> {
  return apiFetch<Facility[]>("/facilities");
}

/** Rooms, equipment and labs, optionally of one facility (queue-resource-service; public). */
export async function listResources(facilityId?: string): Promise<Resource[]> {
  return apiFetch<Resource[]>(facilityId ? `/resources?facilityId=${facilityId}` : "/resources");
}

/** STAFF, ADMIN and SUPER_ADMIN. */
export async function setResourceStatus(id: string, status: ResourceStatus): Promise<Resource> {
  return apiFetch<Resource>(`/resources/${id}`, { method: "PATCH", body: { status } });
}

/** ADMIN and SUPER_ADMIN. 409 RESOURCE_EXISTS if the facility already has this name. */
export async function createResource(input: Omit<Resource, "id" | "status">): Promise<Resource> {
  return apiFetch<Resource>("/resources", { method: "POST", body: input });
}

/** Status: STAFF and up; the other fields: ADMIN and SUPER_ADMIN. Sends only what changed. */
export async function updateResource(current: Resource, input: Partial<Omit<Resource, "id">>): Promise<Resource> {
  const changes = Object.fromEntries(
    Object.entries(input).filter(([k, v]) => v !== undefined && v !== current[k as keyof Resource]),
  );
  if (Object.keys(changes).length === 0) return current;
  return apiFetch<Resource>(`/resources/${current.id}`, { method: "PATCH", body: changes });
}

/** ADMIN and SUPER_ADMIN. */
export async function deleteResource(id: string): Promise<void> {
  await apiFetch<void>(`/resources/${id}`, { method: "DELETE" });
}

/** Cities that have at least one active doctor, for the search filter. */
export async function listCities(): Promise<string[]> {
  return apiFetch<string[]>("/doctors/cities");
}
