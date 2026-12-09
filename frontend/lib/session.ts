/**
 * Who is signed in: shared types and helpers, safe for Client Components.
 * The session itself is read on the server by getSession() in lib/auth/session.ts.
 */
import type { Role, User } from "./api/types";

export interface Session {
  user: User;
  /**
   * Bearer token for apiFetch() on the server. Absent in Client Components (pass them
   * clientSession(session)): in the browser, /api/gateway adds the token from the httpOnly cookie.
   */
  accessToken?: string;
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

/** The session without its token, for props of Client Components. */
export const clientSession = (session: Session): Session => ({ user: session.user });

export const fullName = (u: Pick<User, "firstName" | "lastName">) => `${u.firstName} ${u.lastName}`;
export const isManager = (role: Role) => role !== "PATIENT";
