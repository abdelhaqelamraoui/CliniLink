/**
 * User & Authentication Service (user-auth-service, MS1), through the API gateway.
 *
 * - /users/me: the signed-in user's own profile (every role).
 * - /admin/users: search, read, create, change the role of, deactivate and reactivate accounts
 *   (ADMIN and SUPER_ADMIN, permission `user:read:any` and friends).
 * - /admin/staff/{id}/assignments: the doctors and facilities a STAFF member works for.
 *
 * Every function works on the server (pass the session with its token) and in the browser (the
 * session has no token there: /api/gateway adds it). Changes that must not run twice send an
 * Idempotency-Key; changes guarded by an optimistic lock send the `version` last read.
 */
import { apiFetch } from "./client";
import type {
  AccountStatus, AssignmentTarget, NewAccount, ProfileInput, Role, StaffAssignments, UserAccount, UserPage, UserSearch,
} from "./types";
import type { Session } from "../session";

// ---------- wire format (snake_case, as user-auth-service sends it) ----------

interface UserProfileDto {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string | null;
  date_of_birth: string | null;
  role: Role;
  status: AccountStatus;
  version: number;
  created_at: string;
  updated_at: string;
}

interface UserPageDto {
  data: UserProfileDto[];
  pagination: { page: number; limit: number; total_records: number; total_pages: number };
}

interface StaffAssignmentsDto {
  staff_user_id: string;
  targets: AssignmentTarget[];
  version: number;
}

const toAccount = (u: UserProfileDto): UserAccount => ({
  id: u.id,
  email: u.email,
  firstName: u.first_name,
  lastName: u.last_name,
  phone: u.phone,
  dateOfBirth: u.date_of_birth,
  role: u.role,
  status: u.status,
  version: u.version,
  createdAt: u.created_at,
  updatedAt: u.updated_at,
});

const toAssignments = (a: StaffAssignmentsDto): StaffAssignments => ({
  staffUserId: a.staff_user_id,
  targets: a.targets,
  version: a.version,
});

/** Empty text means "no value" for the optional fields. */
const orNull = (value: string | null | undefined) => (value && value.trim() ? value.trim() : null);

// ---------- rules mirrored from user-auth-service (src/domain/policies.py) ----------
// The service enforces them (403 ROLE_NOT_ASSIGNABLE / FORBIDDEN); the UI only hides what would fail.

export const ALL_ROLES: Role[] = ["PATIENT", "DOCTOR", "STAFF", "ADMIN", "SUPER_ADMIN"];
export const ACCOUNT_STATUSES: AccountStatus[] = ["ACTIVE", "PENDING", "DEACTIVATED"];

/** True for the back-office roles that may manage accounts (permission `user:read:any`). */
export const canManageUsers = (role: Role) => role === "ADMIN" || role === "SUPER_ADMIN";

/** Roles `actor` may give, on creation or with a role change. */
export function assignableRoles(actor: Role): Role[] {
  if (actor === "SUPER_ADMIN") return ALL_ROLES;
  if (actor === "ADMIN") return ["DOCTOR", "STAFF"];
  return [];
}

/** Whether `actor` may change the role of, deactivate or reactivate an account holding `target`. */
export function canManageAccount(actor: Role, target: Role): boolean {
  if (actor === "SUPER_ADMIN") return true;
  if (actor === "ADMIN") return target === "PATIENT" || target === "DOCTOR" || target === "STAFF";
  return false;
}

// ---------- my profile (/users/me) ----------

export async function getMyProfile(session: Session): Promise<UserAccount> {
  return toAccount(await apiFetch<UserProfileDto>("/users/me", { token: session.accessToken }));
}

/** 409 VERSION_CONFLICT when the profile changed since `version` was read. */
export async function updateMyProfile(session: Session, input: ProfileInput, version: number): Promise<UserAccount> {
  const updated = await apiFetch<UserProfileDto>("/users/me", {
    method: "PUT",
    body: {
      first_name: input.firstName.trim(),
      last_name: input.lastName.trim(),
      phone: orNull(input.phone),
      date_of_birth: orNull(input.dateOfBirth),
      version,
    },
    token: session.accessToken,
  });
  return toAccount(updated);
}

// ---------- accounts (/admin/users) ----------

export const USER_PAGE_SIZE = 20;

export async function searchUsers(session: Session, search: UserSearch = {}): Promise<UserPage> {
  const query = new URLSearchParams({ page: String(search.page ?? 1), limit: String(search.limit ?? USER_PAGE_SIZE) });
  if (search.q?.trim()) query.set("q", search.q.trim());
  if (search.role) query.set("role", search.role);
  if (search.status) query.set("status", search.status);
  const page = await apiFetch<UserPageDto>(`/admin/users?${query}`, { token: session.accessToken });
  return {
    items: page.data.map(toAccount),
    page: page.pagination.page,
    limit: page.pagination.limit,
    total: page.pagination.total_records,
    totalPages: page.pagination.total_pages,
  };
}

export async function getUser(session: Session, id: string): Promise<UserAccount> {
  return toAccount(await apiFetch<UserProfileDto>(`/admin/users/${id}`, { token: session.accessToken }));
}

/**
 * Creates the account in Keycloak and user-auth-service. The person gets an email to verify the
 * address and set a password; `setupEmailSent` is false when that email could not be sent.
 * 409 EMAIL_ALREADY_REGISTERED, 403 ROLE_NOT_ASSIGNABLE.
 */
export async function createUser(
  session: Session, input: NewAccount, idempotencyKey: string,
): Promise<{ account: UserAccount; setupEmailSent: boolean }> {
  const created = await apiFetch<UserProfileDto & { setup_email_sent: boolean }>("/admin/users", {
    method: "POST",
    body: {
      email: input.email.trim(),
      first_name: input.firstName.trim(),
      last_name: input.lastName.trim(),
      role: input.role,
      phone: orNull(input.phone),
      date_of_birth: orNull(input.dateOfBirth),
    },
    idempotencyKey,
    token: session.accessToken,
  });
  return { account: toAccount(created), setupEmailSent: created.setup_email_sent };
}

/** 409 VERSION_CONFLICT (stale version) or LAST_SUPER_ADMIN, 403 ROLE_NOT_ASSIGNABLE. */
export async function changeRole(session: Session, id: string, role: Role, version: number): Promise<UserAccount> {
  const updated = await apiFetch<UserProfileDto>(`/admin/users/${id}/roles`, {
    method: "PUT",
    body: { role, version },
    token: session.accessToken,
  });
  return toAccount(updated);
}

/** Deactivating also disables the Keycloak user and ends their sessions; reactivating undoes it. */
export async function setAccountActive(session: Session, id: string, active: boolean): Promise<UserAccount> {
  const updated = await apiFetch<UserProfileDto>(`/admin/users/${id}/${active ? "reactivate" : "deactivate"}`, {
    method: "POST",
    idempotencyKey: crypto.randomUUID(),
    token: session.accessToken,
  });
  return toAccount(updated);
}

// ---------- staff assignments (/admin/staff/{id}/assignments) ----------

export async function getStaffAssignments(session: Session, staffId: string): Promise<StaffAssignments> {
  return toAssignments(await apiFetch<StaffAssignmentsDto>(`/admin/staff/${staffId}/assignments`, { token: session.accessToken }));
}

/** Sends the COMPLETE new set: targets left out are removed. 409 VERSION_CONFLICT when stale. */
export async function replaceStaffAssignments(
  session: Session, staffId: string, targets: AssignmentTarget[], version: number,
): Promise<StaffAssignments> {
  const updated = await apiFetch<StaffAssignmentsDto>(`/admin/staff/${staffId}/assignments`, {
    method: "PUT",
    body: { targets, version },
    token: session.accessToken,
  });
  return toAssignments(updated);
}
