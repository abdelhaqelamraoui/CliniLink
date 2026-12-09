/** Appointment Management Service: booking, cancellation, check-in, status. */
import { ApiError, mock, mockError } from "./client";
import { appointments, DEMO_TAKEN_TIME, DEMO_TIMEOUT_TIME, doctorAgenda, doctors } from "./mock-data";
import type { Appointment, BookingRequest } from "./types";
import type { Session } from "../session";

/** TODO(api): apiFetch<Appointment[]>("/appointments/me", { token: session.accessToken }) */
export async function listMyAppointments(_session: Session): Promise<Appointment[]> {
  return mock(appointments);
}

/** TODO(api): apiFetch<Appointment[]>(`/doctors/${doctorId}/appointments?date=${date}`, { token }) */
export async function listDoctorAppointments(_session: Session, _doctorId: string, _date: string): Promise<Appointment[]> {
  return mock(doctorAgenda);
}

/** TODO(api): apiFetch<Appointment>(`/appointments/${id}`, { token }) */
export async function getAppointment(_session: Session, id: string): Promise<Appointment | null> {
  return mock([...appointments, ...doctorAgenda].find((a) => a.id === id) ?? null);
}

/**
 * TODO(api): apiFetch<Appointment>("/appointments", { method: "POST", body: request, idempotencyKey, token })
 *
 * The same idempotencyKey is reused if the user retries, so a lost response never books twice.
 * Outcomes the UI handles: 201 confirmed, 409 SLOT_TAKEN, TIMEOUT (unknown: see findBooking).
 * Demo: 11:30 slots answer SLOT_TAKEN, 16:30 slots time out (and are then found confirmed).
 */
export async function bookAppointment(_session: Session, request: BookingRequest, _idempotencyKey: string): Promise<Appointment> {
  const time = request.start.slice(11, 16);
  if (time === DEMO_TAKEN_TIME) return mockError(409, "SLOT_TAKEN", "Another patient booked this slot a moment ago.", 600);
  if (time === DEMO_TIMEOUT_TIME) return mockError(0, "TIMEOUT", "No response from the server.", 1500);
  return mock(demoBooking(request), 600);
}

/**
 * After a timeout: asks whether the booking with this idempotency key went through.
 * TODO(api): apiFetch<Appointment | null>(`/appointments/requests/${idempotencyKey}`, { token })
 */
export async function findBooking(_session: Session, request: BookingRequest, _idempotencyKey: string): Promise<Appointment | null> {
  return mock(demoBooking(request), 800);
}

function demoBooking(request: BookingRequest): Appointment {
  const d = doctors().find((x) => x.id === request.doctorId);
  if (!d) throw new ApiError(404, "DOCTOR_NOT_FOUND", "Unknown doctor.");
  const end = new Date(`${request.start}Z`);
  end.setUTCMinutes(end.getUTCMinutes() + 30);
  return {
    id: crypto.randomUUID(), patientId: "00000000-0000-4000-8000-000000000001", patientName: "Amine Rahmani",
    doctorId: d.id, doctorName: `Dr. ${d.firstName} ${d.lastName}`, specialty: d.specialty, facilityName: d.facilityName,
    start: request.start, end: end.toISOString().slice(0, 19), status: "CONFIRMED", price: d.price, reason: request.reason,
  };
}

/** TODO(api): apiFetch<Appointment>(`/appointments/${id}/cancel`, { method: "POST", body: { reason }, idempotencyKey, token }) */
export async function cancelAppointment(_session: Session, id: string, _reason?: string): Promise<Appointment> {
  const a = [...appointments, ...doctorAgenda].find((x) => x.id === id);
  if (!a) return mockError(404, "APPOINTMENT_NOT_FOUND", "Unknown appointment.");
  if (a.status !== "CONFIRMED" && a.status !== "CHECKED_IN") return mockError(409, "INVALID_STATUS", "This appointment can no longer be cancelled.");
  return mock({ ...a, status: "CANCELLED" as const });
}

/** TODO(api): apiFetch<Appointment>(`/appointments/${id}/reschedule`, { method: "POST", body: { start }, idempotencyKey, token }) */
export async function rescheduleAppointment(_session: Session, id: string, start: string): Promise<Appointment> {
  const a = appointments.find((x) => x.id === id);
  if (!a) return mockError(404, "APPOINTMENT_NOT_FOUND", "Unknown appointment.");
  if (start.slice(11, 16) === DEMO_TAKEN_TIME) return mockError(409, "SLOT_TAKEN", "Another patient booked this slot a moment ago.");
  const end = new Date(`${start}Z`);
  end.setUTCMinutes(end.getUTCMinutes() + 30);
  return mock({ ...a, start, end: end.toISOString().slice(0, 19) });
}

/** Staff / doctor marks the patient as arrived. TODO(api): POST `/appointments/${id}/check-in` */
export async function checkIn(_session: Session, id: string): Promise<Appointment> {
  const a = doctorAgenda.find((x) => x.id === id);
  return a ? mock({ ...a, status: "CHECKED_IN" as const }) : mockError(404, "APPOINTMENT_NOT_FOUND", "Unknown appointment.");
}

/** TODO(api): POST `/appointments/${id}/no-show` */
export async function markNoShow(_session: Session, id: string): Promise<Appointment> {
  const a = doctorAgenda.find((x) => x.id === id);
  return a ? mock({ ...a, status: "NO_SHOW" as const }) : mockError(404, "APPOINTMENT_NOT_FOUND", "Unknown appointment.");
}
