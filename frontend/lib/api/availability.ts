/**
 * Doctor & Availability Service (doctor-availability-service), through the API gateway: free
 * slots, working hours, absences and prices.
 *
 * Slots are public. The rest belongs to the doctor (or staff): on the server pass the session;
 * in the browser /api/gateway adds the token.
 */
import { apiFetch } from "./client";
import type { Absence, Slot, WorkingDay } from "./types";
import type { Session } from "../session";

/** Slots from today (clinic time, ISO with offset); `available` is false when already booked. */
export async function getSlots(doctorId: string, days = 7): Promise<Slot[]> {
  return apiFetch<Slot[]>(`/doctors/${doctorId}/slots?days=${days}`);
}

/** The seven weekdays, Monday (1) first. */
export async function getWorkingHours(doctorId: string, session?: Session): Promise<WorkingDay[]> {
  return apiFetch<WorkingDay[]>(`/doctors/${doctorId}/working-hours`, { token: session?.accessToken });
}

/**
 * 409 WORKING_HOURS_CONFLICT when booked appointments would fall outside the new hours: they
 * must be moved or cancelled first.
 */
export async function saveWorkingHours(doctorId: string, days: WorkingDay[], session?: Session): Promise<WorkingDay[]> {
  return apiFetch<WorkingDay[]>(`/doctors/${doctorId}/working-hours`, { method: "PUT", body: days, token: session?.accessToken });
}

export async function listAbsences(doctorId: string, session?: Session): Promise<Absence[]> {
  return apiFetch<Absence[]>(`/doctors/${doctorId}/absences`, { token: session?.accessToken });
}

/**
 * The service publishes doctor.absence_recorded: appointment-service cancels the appointments
 * in the range and notification-service tells the patients. 409 ABSENCE_OVERLAP if it overlaps
 * another absence.
 */
export async function addAbsence(doctorId: string, absence: Omit<Absence, "id">, session?: Session): Promise<Absence> {
  return apiFetch<Absence>(`/doctors/${doctorId}/absences`, { method: "POST", body: absence, token: session?.accessToken });
}

export async function deleteAbsence(doctorId: string, absenceId: string, session?: Session): Promise<void> {
  await apiFetch<void>(`/doctors/${doctorId}/absences/${absenceId}`, { method: "DELETE", token: session?.accessToken });
}

export async function savePrice(doctorId: string, price: number, session?: Session): Promise<number> {
  const saved = await apiFetch<{ price: number }>(`/doctors/${doctorId}/price`, { method: "PUT", body: { price }, token: session?.accessToken });
  return saved.price;
}
