/** Doctor & Availability Service: free slots, working hours, absences and prices. */
import { mock } from "./client";
import { absences, slotsFor, workingHours } from "./mock-data";
import type { Absence, Slot, WorkingDay } from "./types";

/** TODO(api): apiFetch<Slot[]>(`/doctors/${doctorId}/slots?from=${from}&days=${days}`) */
export async function getSlots(doctorId: string, days = 7): Promise<Slot[]> {
  return mock(slotsFor(doctorId, days));
}

/** TODO(api): apiFetch<WorkingDay[]>(`/doctors/${doctorId}/working-hours`, { token }) */
export async function getWorkingHours(_doctorId: string): Promise<WorkingDay[]> {
  return mock(workingHours);
}

/** TODO(api): apiFetch(`/doctors/${doctorId}/working-hours`, { method: "PUT", body: days, token }) */
export async function saveWorkingHours(_doctorId: string, days: WorkingDay[]): Promise<WorkingDay[]> {
  return mock(days);
}

/** TODO(api): apiFetch<Absence[]>(`/doctors/${doctorId}/absences`, { token }) */
export async function listAbsences(_doctorId: string): Promise<Absence[]> {
  return mock(absences);
}

/**
 * TODO(api): apiFetch<Absence>(`/doctors/${doctorId}/absences`, { method: "POST", body: absence, token })
 * The service publishes doctor.absence.recorded; affected appointments are cancelled and patients told.
 */
export async function addAbsence(_doctorId: string, absence: Omit<Absence, "id">): Promise<Absence> {
  return mock({ ...absence, id: crypto.randomUUID() });
}

/** TODO(api): apiFetch(`/doctors/${doctorId}/absences/${absenceId}`, { method: "DELETE", token }) */
export async function deleteAbsence(_doctorId: string, _absenceId: string): Promise<void> {
  return mock(undefined);
}

/** TODO(api): apiFetch(`/doctors/${doctorId}/price`, { method: "PUT", body: { price }, token }) */
export async function savePrice(_doctorId: string, price: number): Promise<number> {
  return mock(price);
}
