import type { EntryStatus } from "./api/types";

/**
 * Manual status changes the queue service accepts (queue-resource-service app/service.py).
 * The UI only offers these; the service still checks them (409 INVALID_TRANSITION).
 */
export const ALLOWED_TRANSITIONS: Record<EntryStatus, EntryStatus[]> = {
  WAITING: ["CALLED", "REMOVED"],
  CALLED: ["IN_CONSULTATION", "WAITING", "REMOVED"],
  IN_CONSULTATION: ["DONE"],
  DONE: [],
  REMOVED: [],
};
