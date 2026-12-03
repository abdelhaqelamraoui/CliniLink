/** Feedback & Ratings Service. */
import { mock, mockError } from "./client";
import type { RatingInput } from "./types";
import type { Session } from "../session";

/**
 * Only after a completed visit, once per appointment (409 ALREADY_RATED).
 * TODO(api): apiFetch(`/ratings`, { method: "POST", body: input, token })
 */
export async function rateAppointment(_session: Session, input: RatingInput): Promise<void> {
  if (input.stars < 1 || input.stars > 5) return mockError(400, "VALIDATION_FAILED", "Choose 1 to 5 stars.");
  return mock(undefined);
}
