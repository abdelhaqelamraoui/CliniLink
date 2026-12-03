/**
 * Who may open which part of the app. Pure module (no Next.js imports): used by proxy.ts,
 * the area layouts and the menus, so they always agree.
 *
 * Role names are Keycloak's realm roles (infra/keycloak/clinilink-realm.json). The services still
 * check every call themselves; this only decides what the UI shows.
 */
import type { Role } from "./api/types";

export const STAFF_ROLES: readonly Role[] = ["STAFF", "ADMIN", "SUPER_ADMIN"];
const ADMINS: readonly Role[] = ["ADMIN", "SUPER_ADMIN"];

/** Most specific prefix first. Paths are without the language (/admin/users, not /en/admin/users). */
const RULES: { prefix: string; roles: readonly Role[] }[] = [
  { prefix: "/patient", roles: ["PATIENT"] },
  { prefix: "/doctor", roles: ["DOCTOR"] },
  { prefix: "/admin/users", roles: ADMINS },
  { prefix: "/admin/doctors", roles: ADMINS },
  { prefix: "/admin", roles: STAFF_ROLES },
];

const matches = (path: string, prefix: string) => path === prefix || path.startsWith(`${prefix}/`);

/** Roles allowed on a path, or null when the path is public. */
export function rolesFor(path: string): readonly Role[] | null {
  return RULES.find((r) => matches(path, r.prefix))?.roles ?? null;
}

export const canOpen = (role: Role, path: string) => rolesFor(path)?.includes(role) ?? true;

/** Where each role lands after signing in. */
export function homeFor(role: Role): string {
  if (role === "PATIENT") return "/patient";
  if (role === "DOCTOR") return "/doctor";
  return "/admin";
}

/** Actions inside the back-office (shared/policy/role-permissions.yaml and MS1's domain rules). */
export type Permission =
  | "queues:manage" // call next, change entry status (staff: only their facilities)
  | "resources:update-status"
  | "resources:create"
  | "doctors:manage"
  | "users:manage"; // read, invite, enable / disable

const PERMISSIONS: Record<Permission, readonly Role[]> = {
  "queues:manage": STAFF_ROLES,
  "resources:update-status": STAFF_ROLES,
  "resources:create": ADMINS,
  "doctors:manage": ADMINS,
  "users:manage": ADMINS,
};

export const can = (role: Role, permission: Permission) => PERMISSIONS[permission].includes(role);

/** Roles a user may give when inviting: an ADMIN may only create DOCTOR and STAFF accounts. */
export function assignableRoles(role: Role): Role[] {
  if (role === "SUPER_ADMIN") return ["STAFF", "DOCTOR", "ADMIN", "SUPER_ADMIN"];
  if (role === "ADMIN") return ["STAFF", "DOCTOR"];
  return [];
}

/** An ADMIN may not deactivate ADMIN or SUPER_ADMIN accounts; nobody deactivates themselves. */
export function canManageAccount(viewer: { id: string; role: Role }, target: { id: string; role: Role }): boolean {
  if (viewer.id === target.id || !can(viewer.role, "users:manage")) return false;
  return viewer.role === "SUPER_ADMIN" || !ADMINS.includes(target.role);
}

/** Only same-site paths are accepted after sign-in (no open redirect to another site). */
export function safeNext(next: string | null | undefined): string | null {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.includes("\\") ? next : null;
}
