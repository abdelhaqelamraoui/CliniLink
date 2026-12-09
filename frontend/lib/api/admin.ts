/**
 * Back-office figures of the day. Accounts and roles: see users.ts (user-auth-service).
 *
 * - appointments and cancellations: appointment-service (GET /appointments/stats, staff only);
 * - listed doctors: doctor-availability-service;
 * - patients waiting and their expected wait: today's queues (queue-resource-service), which the
 *   overview page loads anyway for its "busiest queues" section.
 */
import { apiFetch } from "./client";
import { listAllDoctors } from "./doctors";
import type { AdminOverview, QueueSnapshot } from "./types";
import type { Session } from "../session";

interface DailyStats {
  date: string;
  booked: number;
  cancelled: number;
  byStatus: Record<string, number>;
}

/** Appointment counts of one clinic-local day (default: today). */
export async function getDailyStats(session: Session, date?: string): Promise<DailyStats> {
  return apiFetch<DailyStats>(`/appointments/stats${date ? `?date=${date}` : ""}`, { token: session.accessToken });
}

export async function getOverview(session: Session, queues: QueueSnapshot[], now = Date.now()): Promise<AdminOverview> {
  const [stats, doctors] = await Promise.all([getDailyStats(session), listAllDoctors(session)]);
  const waiting = queues.flatMap((q) => q.waiting);
  // Minutes until each waiting patient's estimated time (0 when already late).
  const waits = waiting.map((e) => Math.max(0, (Date.parse(e.estimated_time) - now) / 60_000));
  return {
    appointmentsToday: stats.booked,
    cancellationsToday: stats.cancelled,
    activeDoctors: doctors.filter((d) => d.active).length,
    patientsWaiting: queues.reduce((n, q) => n + q.waiting_count, 0),
    averageWaitMinutes: waits.length ? Math.round(waits.reduce((a, b) => a + b, 0) / waits.length) : 0,
  };
}
