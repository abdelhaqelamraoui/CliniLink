/** Session shape and user helpers. Pure: safe in Client Components (lib/session.ts is server-only). */
import type { Role, User } from "./api/types";

export interface Session {
  user: User;
  /** Bearer token for apiFetch(). TODO(auth): the Keycloak access token. */
  accessToken: string;
}

export const fullName = (u: Pick<User, "firstName" | "lastName">) => `${u.firstName} ${u.lastName}`;
export const isManager = (role: Role) => role !== "PATIENT";
