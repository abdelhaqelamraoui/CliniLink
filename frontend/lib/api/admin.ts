/** Back-office figures of the day. Accounts and roles: see users.ts (user-auth-service). */
import { mock } from "./client";
import { overview } from "./mock-data";
import type { AdminOverview } from "./types";
import type { Session } from "../session";

/**
 * TODO(api): no service gives these figures yet (appointments, queues, ratings of the day).
 * Aggregate them from the services once they exist, or add a gateway route for it.
 */
export async function getOverview(_session: Session): Promise<AdminOverview> {
  return mock(overview);
}
