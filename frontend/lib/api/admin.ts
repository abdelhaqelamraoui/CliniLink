/** Back-office: users and roles (user-auth-service, through the gateway), and the day's figures. */
import { apiFetch, mock } from "./client";
import { overview } from "./mock-data";
import type { AdminOverview, Role, StaffMember } from "./types";
import type { Session } from "../session";

/** A user profile as user-auth-service returns it (UserProfileResponse). */
interface UserProfile {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string | null;
  role: Role;
  status: "ACTIVE" | "DEACTIVATED" | "PENDING";
  version: number;
}

interface UserPage {
  data: UserProfile[];
  pagination: { page: number; limit: number; total_records: number; total_pages: number };
}

const STAFF_ROLES: Role[] = ["STAFF", "ADMIN", "SUPER_ADMIN"];

const toStaffMember = (u: UserProfile): StaffMember => ({
  id: u.id,
  firstName: u.first_name,
  lastName: u.last_name,
  email: u.email,
  role: u.role,
  // Facility assignments live at /admin/staff/{id}/assignments (facility ids, no names yet).
  facilityName: "",
  active: u.status !== "DEACTIVATED",
});

/**
 * TODO(api): no service gives these figures yet (appointments, queues, ratings of the day).
 * Aggregate them from the services once they exist, or add a gateway route for it.
 */
export async function getOverview(_session: Session): Promise<AdminOverview> {
  return mock(overview);
}

/** Staff, admins and super admins (one call per role: the filter takes a single role). */
export async function listStaff(session: Session): Promise<StaffMember[]> {
  const pages = await Promise.all(STAFF_ROLES.map((role) =>
    apiFetch<UserPage>(`/admin/users?role=${role}&limit=100`, { token: session.accessToken })));
  return pages.flatMap((p) => p.data).map(toStaffMember);
}

/**
 * Creates the account in Keycloak and user-auth-service; the person gets an email to set their
 * password. Only SUPER_ADMIN may create ADMIN accounts (403 otherwise).
 */
export async function inviteStaff(session: Session, input: { firstName: string; lastName: string; email: string; role: Role; facilityName: string }): Promise<StaffMember> {
  const created = await apiFetch<UserProfile>("/admin/users", {
    method: "POST",
    body: { email: input.email, first_name: input.firstName, last_name: input.lastName, role: input.role },
    idempotencyKey: crypto.randomUUID(),
    token: session.accessToken,
  });
  return { ...toStaffMember(created), facilityName: input.facilityName };
}

export async function setStaffActive(session: Session, id: string, active: boolean): Promise<StaffMember> {
  const updated = await apiFetch<UserProfile>(`/admin/users/${id}/${active ? "reactivate" : "deactivate"}`, {
    method: "POST",
    idempotencyKey: crypto.randomUUID(),
    token: session.accessToken,
  });
  return toStaffMember(updated);
}
