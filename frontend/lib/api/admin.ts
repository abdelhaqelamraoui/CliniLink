/** Back-office: users and roles (Identity & Access Service), and the day's figures. */
import { mock, mockError } from "./client";
import { overview, staff } from "./mock-data";
import type { AdminOverview, Role, StaffMember } from "./types";
import type { Session } from "../session";

/** TODO(api): aggregate from the services, or apiFetch<AdminOverview>("/admin/overview", { token }) */
export async function getOverview(_session: Session): Promise<AdminOverview> {
  return mock(overview);
}

/** TODO(api): apiFetch<StaffMember[]>("/users?role=STAFF,ADMIN,SUPER_ADMIN", { token }) */
export async function listStaff(_session: Session): Promise<StaffMember[]> {
  return mock(staff);
}

/** Only SUPER_ADMIN may grant ADMIN (403 otherwise). TODO(api): apiFetch<StaffMember>("/users", { method: "POST", body: input, token }) */
export async function inviteStaff(session: Session, input: { firstName: string; lastName: string; email: string; role: Role; facilityName: string }): Promise<StaffMember> {
  if (input.role !== "STAFF" && session.user.role !== "SUPER_ADMIN") {
    return mockError(403, "FORBIDDEN", "Only a super administrator can create administrators.");
  }
  return mock({ ...input, id: crypto.randomUUID(), active: true });
}

/** TODO(api): apiFetch<StaffMember>(`/users/${id}`, { method: "PATCH", body: { active }, token }) */
export async function setStaffActive(_session: Session, id: string, active: boolean): Promise<StaffMember> {
  const s = staff.find((x) => x.id === id);
  return s ? mock({ ...s, active }) : mockError(404, "USER_NOT_FOUND", "Unknown user.");
}
