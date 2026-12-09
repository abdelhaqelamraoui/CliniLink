/**
 * The role-to-permission policy of user-auth-service, for the back office's roles page.
 * Mirrors shared/policy/role-permissions.yaml (the source of truth, synced into the service's
 * database with `ms1-cli sync-policy`): update both together.
 */
import type { Role } from "./api/types";

export const PERMISSIONS = [
  "profile:read:self",
  "profile:update:self",
  "user:read:any",
  "user:create:privileged",
  "user:deactivate",
  "role:assign",
  "staff:assign",
  "audit:read",
  "dlq:inspect",
  "dlq:replay",
] as const;

export type Permission = (typeof PERMISSIONS)[number];

const self: Permission[] = ["profile:read:self", "profile:update:self"];
const admin: Permission[] = [...self, "user:read:any", "user:create:privileged", "user:deactivate", "role:assign", "staff:assign", "dlq:inspect", "dlq:replay"];

export const ROLE_PERMISSIONS: Record<Role, Permission[]> = {
  PATIENT: self,
  DOCTOR: self,
  STAFF: self,
  ADMIN: admin,
  SUPER_ADMIN: [...admin, "audit:read"],
};
