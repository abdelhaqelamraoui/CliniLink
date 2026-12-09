/** Feedback Service (feedback-service), through the API gateway. */
import { apiFetch } from "./client";
import type { Rating, RatingInput } from "./types";
import type { Session } from "../session";

/**
 * Only the patient of a completed visit, once (409 ALREADY_RATED, 409 NOT_COMPLETED).
 * The score updates the doctor's average in doctor-availability-service (doctor.rated).
 */
export async function rateAppointment(session: Session, input: RatingInput): Promise<Rating> {
  return apiFetch<Rating>("/ratings", { method: "POST", body: input, token: session.accessToken });
}

/** The signed-in patient's ratings: tells which visits were already rated. */
export async function listMyRatings(session: Session): Promise<Rating[]> {
  return apiFetch<Rating[]>("/ratings/me", { token: session.accessToken });
}
