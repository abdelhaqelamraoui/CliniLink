import { mock, mockError } from "./client";
import { users } from "./mock-data";
import type { Role, User } from "./types";

export interface SignUpInput {
  firstName: string;
  lastName: string;
  email: string;
  phone?: string;
  password: string;
}

/**
 * TODO(api): Keycloak handles sign-in (redirect to its login page, OIDC code flow).
 * This form-based placeholder only lets the demo pick an account.
 */
export async function signIn(email: string, password: string): Promise<User> {
  // Demo: the accounts of mock-data.ts, with any non-empty password.
  const user = Object.values(users).find((u) => u.email === email.trim().toLowerCase());
  return user && password ? mock<User>(user) : mockError(401, "INVALID_CREDENTIALS", "Wrong email or password.");
}

/** TODO(api): apiFetch<User>("/users/register", { method: "POST", body: input }) */
export async function signUp(input: SignUpInput): Promise<User> {
  return mock<User>({ id: crypto.randomUUID(), role: "PATIENT" satisfies Role, ...input });
}

/** TODO(auth): end the Keycloak session and clear the cookie. */
export async function signOut(): Promise<void> {
  return mock(undefined);
}
