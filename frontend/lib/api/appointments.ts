/**
 * Appointment Service (appointment-service), through the API gateway: booking, cancellation,
 * rescheduling, check-in and the visit status. The patient is always the signed-in user (from
 * the token); the service never takes it from the request.
 *
 * On the server pass the session; in the browser /api/gateway adds the token.
 */
import { ApiError, apiFetch } from "./client";
import { listMyRatings } from "./ratings";
import { listDoctorReports, listMyReports } from "./reports";
import type { Appointment, BookingRequest } from "./types";
import type { Session } from "../session";

const token = (session?: Session) => session?.accessToken;

/** The flags come from other services: if one is down, the list still shows, without them. */
async function ids(load: Promise<{ appointmentId: string }[]>): Promise<Set<string>> {
  try {
    return new Set((await load).map((x) => x.appointmentId));
  } catch {
    return new Set();
  }
}

/** The signed-in patient's appointments, with `rated` (feedback) and `hasReport` (medical records). */
export async function listMyAppointments(session: Session): Promise<Appointment[]> {
  const [items, rated, reported] = await Promise.all([
    apiFetch<Appointment[]>("/appointments/me", { token: token(session) }),
    ids(listMyRatings(session)),
    ids(listMyReports(session)),
  ]);
  return items.map((a) => ({ ...a, rated: rated.has(a.id), hasReport: reported.has(a.id) }));
}

/** One clinic-local day (YYYY-MM-DD) of a doctor's agenda (the doctor themself, or staff), with `hasReport`. */
export async function listDoctorAppointments(session: Session, doctorId: string, date: string): Promise<Appointment[]> {
  const [items, reported] = await Promise.all([
    apiFetch<Appointment[]>(`/doctors/${doctorId}/appointments?date=${date}`, { token: token(session) }),
    ids(listDoctorReports(session, doctorId)),
  ]);
  return items.map((a) => ({ ...a, hasReport: reported.has(a.id) }));
}

export async function getAppointment(session: Session, id: string): Promise<Appointment | null> {
  try {
    return await apiFetch<Appointment>(`/appointments/${id}`, { token: token(session) });
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

/**
 * The same idempotencyKey is reused if the user retries, so a lost response never books twice.
 * Outcomes the UI handles: 201 confirmed, 409 SLOT_TAKEN (someone was faster) or
 * SLOT_UNAVAILABLE (outside hours, absence), TIMEOUT (unknown: see findBooking).
 */
export async function bookAppointment(session: Session, request: BookingRequest, idempotencyKey: string): Promise<Appointment> {
  return apiFetch<Appointment>("/appointments", { method: "POST", body: request, idempotencyKey, token: token(session) });
}

/** After a timeout: did the booking sent with this idempotency key go through? */
export async function findBooking(session: Session, _request: BookingRequest, idempotencyKey: string): Promise<Appointment | null> {
  try {
    return await apiFetch<Appointment>(`/appointments/requests/${encodeURIComponent(idempotencyKey)}`, { token: token(session) });
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

/** 409 INVALID_STATUS when already ended, NOTICE_TOO_SHORT when patients cancel too late. */
export async function cancelAppointment(session: Session, id: string, reason?: string): Promise<Appointment> {
  return apiFetch<Appointment>(`/appointments/${id}/cancel`, { method: "POST", body: { reason: reason ?? null }, token: token(session) });
}

/** Same doctor, another slot. 409 SLOT_TAKEN / SLOT_UNAVAILABLE / NOTICE_TOO_SHORT. */
export async function rescheduleAppointment(session: Session, id: string, start: string): Promise<Appointment> {
  return apiFetch<Appointment>(`/appointments/${id}/reschedule`, { method: "POST", body: { start }, token: token(session) });
}

/** The doctor or staff marks the patient as arrived (opens two hours before the start). */
export async function checkIn(session: Session, id: string): Promise<Appointment> {
  return apiFetch<Appointment>(`/appointments/${id}/check-in`, { method: "POST", token: token(session) });
}

/** The doctor or staff notes that the patient did not come (once the appointment started). */
export async function markNoShow(session: Session, id: string): Promise<Appointment> {
  return apiFetch<Appointment>(`/appointments/${id}/no-show`, { method: "POST", token: token(session) });
}

/** The consultation took place: the patient can rate it and the doctor write the report. */
export async function completeAppointment(session: Session, id: string): Promise<Appointment> {
  return apiFetch<Appointment>(`/appointments/${id}/complete`, { method: "POST", token: token(session) });
}
