/**
 * Who is signed in. Placeholder: each area of the app uses a fixed demo user.
 *
 * TODO(auth): sign in with Keycloak (OpenID Connect, authorization code + PKCE), keep the tokens
 * in an httpOnly cookie, and read them here. The role comes from the token's realm_access.roles.
 */
import { users } from "./api/mock-data";
import type { Role, User } from "./api/types";

export interface Session {
  user: User;
  /** Bearer token for apiFetch(). */
  accessToken: string;
}

export type Area = "patient" | "doctor" | "staff" | "admin";

export const areaHome: Record<Area, string> = {
  patient: "/patient",
  doctor: "/doctor",
  staff: "/admin",
  admin: "/admin",
};

export function areaForRole(role: Role): Area {
  if (role === "PATIENT") return "patient";
  if (role === "DOCTOR") return "doctor";
  return role === "STAFF" ? "staff" : "admin";
}

export async function getSession(area: Area): Promise<Session> {
  // TODO(auth): return the real session, or redirect to /sign-in when there is none.
  return { user: users[area], accessToken: "demo-token" };
}

export const fullName = (u: Pick<User, "firstName" | "lastName">) => `${u.firstName} ${u.lastName}`;
export const isManager = (role: Role) => role !== "PATIENT";
