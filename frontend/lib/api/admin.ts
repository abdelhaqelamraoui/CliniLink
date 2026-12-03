/** Back-office: users and roles (Identity & Access Service), and the day's figures. */
import { mock, mockError } from "./client";
import { overview, staff } from "./mock-data";
import type { AdminOverview, Role, StaffMember } from "./types";
import { assignableRoles, canManageAccount } from "../access";
import type { Session } from "../user";

/** TODO(api): aggregate from the services, or apiFetch<AdminOverview>("/admin/overview", { token }); for staff, scoped to their facilities. */
export async function getOverview(_session: Session): Promise<AdminOverview> {
  return mock(overview);
}

/** TODO(api): apiFetch<StaffMember[]>("/users?role=STAFF,ADMIN,SUPER_ADMIN", { token }) */
export async function listStaff(_session: Session): Promise<StaffMember[]> {
  return mock(staff);
}

/**
 * An ADMIN may create DOCTOR and STAFF accounts only; a SUPER_ADMIN any (403 otherwise).
 * TODO(api): apiFetch<StaffMember>("/users", { method: "POST", body: input, token })
 */
export async function inviteStaff(session: Session, input: { firstName: string; lastName: string; email: string; role: Role; facilityName: string }): Promise<StaffMember> {
  if (!assignableRoles(session.user.role).includes(input.role)) {
    return mockError(403, "FORBIDDEN", "You cannot create an account with this role.");
  }
  return mock({ ...input, id: crypto.randomUUID(), active: true });
}

/** TODO(api): apiFetch<StaffMember>(`/users/${id}`, { method: "PATCH", body: { active }, token }) */
export async function setStaffActive(session: Session, id: string, active: boolean): Promise<StaffMember> {
  const s = staff.find((x) => x.id === id);
  if (!s) return mockError(404, "USER_NOT_FOUND", "Unknown user.");
  if (!canManageAccount(session.user, s)) return mockError(403, "FORBIDDEN", "You cannot change this account.");
  return mock({ ...s, active });
}
