/**
 * Queue & Resource Management Service (queue-resource-service).
 * Endpoints and shapes: queue-resource-service/contracts/openapi.yaml.
 */
import { WS_BASE_URL, mock, mockError } from "./client";
import { addDays, queues, todayIso, type MockEntry, type MockQueue } from "./mock-data";
import type { EntryStatus, EntryView, MyQueueEntry, QueueSnapshot, QueueType } from "./types";
import { ALLOWED_TRANSITIONS } from "../queue-rules";
import { isManager, type Session } from "../user";

const ACTIVE: EntryStatus[] = ["WAITING", "CALLED", "IN_CONSULTATION"];

/** TODO(api): apiFetch<QueueSnapshot>(`/queues/doctors/${doctorId}?date=${date}`, { token }) */
export async function getDoctorQueue(session: Session, doctorId: string, date = todayIso()): Promise<QueueSnapshot> {
  return mock(snapshot("DOCTOR", doctorId, date, session));
}

/** TODO(api): apiFetch<QueueSnapshot>(`/queues/resources/${resourceId}?date=${date}`, { token }) */
export async function getResourceQueue(session: Session, resourceId: string, date = todayIso()): Promise<QueueSnapshot> {
  return mock(snapshot("RESOURCE", resourceId, date, session));
}

/** The caller's own places in today's and upcoming queues. TODO(api): apiFetch<MyQueueEntry[]>("/queues/me", { token }) */
export async function getMyQueues(session: Session): Promise<MyQueueEntry[]> {
  const mine: MyQueueEntry[] = [];
  for (const q of queues.filter((x) => x.date >= todayIso())) {
    const snap = snapshot(q.type, q.ownerId, q.date, session);
    for (const e of [...snap.current, ...snap.waiting].filter((v) => v.is_mine)) {
      mine.push({ queue_id: q.id, type: q.type, doctor_id: snap.doctor_id, resource_id: snap.resource_id, date: q.date, entry: e });
    }
  }
  return mock(mine);
}

/**
 * Every queue of the day, for the back-office board.
 * TODO(api): the queue service has no list endpoint yet. Either add GET /queues?date=&facility_id=,
 * or call getDoctorQueue / getResourceQueue for each doctor and resource of the facility.
 */
export async function listQueues(session: Session, date = todayIso()): Promise<QueueSnapshot[]> {
  // Staff only see the facilities they are assigned to (the service will filter on the token's user).
  const scope = session.user.role === "STAFF" ? session.user.facilityIds ?? [] : null;
  return mock(
    queues
      .filter((q) => q.date === date && (!scope || scope.includes(q.facilityId)))
      .map((q) => snapshot(q.type, q.ownerId, q.date, session)),
  );
}

/** 409 QUEUE_EMPTY when nobody waits. TODO(api): apiFetch<{ called: EntryView; queue: QueueSnapshot }>(`/queues/${queueId}/call-next`, { method: "POST", token }) */
export async function callNext(session: Session, queueId: string): Promise<{ called: EntryView; queue: QueueSnapshot }> {
  const q = queues.find((x) => x.id === queueId);
  if (!q) return mockError(404, "QUEUE_NOT_FOUND", "Unknown queue.");
  const next = ordered(q).find((e) => e.status === "WAITING");
  if (!next) return mockError(409, "QUEUE_EMPTY", "No patient is waiting in this queue.");
  next.status = "CALLED";
  const queue = snapshot(q.type, q.ownerId, q.date, session);
  return mock({ called: queue.current.find((v) => v.entry_id === next.id)!, queue });
}

/** 409 INVALID_TRANSITION for moves outside ALLOWED_TRANSITIONS. TODO(api): apiFetch<QueueSnapshot>(`/queues/${queueId}/entries/${entryId}`, { method: "PATCH", body: { status }, token }) */
export async function changeEntryStatus(session: Session, queueId: string, entryId: string, status: EntryStatus): Promise<QueueSnapshot> {
  const q = queues.find((x) => x.id === queueId);
  const e = q?.entries.find((x) => x.id === entryId);
  if (!q || !e) return mockError(404, "ENTRY_NOT_FOUND", "Unknown queue entry.");
  if (!ALLOWED_TRANSITIONS[e.status].includes(status)) {
    return mockError(409, "INVALID_TRANSITION", `Cannot go from ${e.status} to ${status}.`);
  }
  e.status = status;
  return mock(snapshot(q.type, q.ownerId, q.date, session));
}

/**
 * Live updates (public, anonymized), for patients and waiting-room screens.
 * Returns a function that stops listening.
 *
 * TODO(api): replace the body with
 *   const ws = new WebSocket(`${WS_BASE_URL}/queues/${type === "DOCTOR" ? "doctors" : "resources"}/${ownerId}?date=${date}`);
 *   ws.onmessage = (m) => onSnapshot(JSON.parse(m.data));
 *   ws.onclose = () => { reconnect with backoff; the server sends a fresh snapshot on connect };
 *   return () => ws.close();
 */
export function subscribeToQueue(type: QueueType, ownerId: string, date: string, onSnapshot: (s: QueueSnapshot) => void): () => void {
  void WS_BASE_URL;
  const timer = setTimeout(() => onSnapshot(snapshot(type, ownerId, date, null)), 300);
  return () => clearTimeout(timer);
}

export const tomorrowIso = () => addDays(todayIso(), 1);

// ---------- mock only: same view rules as the service (app/service.py build_snapshot) ----------

function ordered(q: MockQueue): MockEntry[] {
  return [...q.entries].sort((a, b) => a.start.localeCompare(b.start));
}

/** viewer null = public view (WebSocket). Managers see patient data, patients see only `is_mine`. */
function snapshot(type: QueueType, ownerId: string, date: string, viewer: Session | null): QueueSnapshot {
  const q = queues.find((x) => x.type === type && x.ownerId === ownerId && x.date === date);
  const entries = q ? ordered(q).filter((e) => ACTIVE.includes(e.status)) : [];
  const full = viewer !== null && isManager(viewer.user.role);
  const view = (e: MockEntry, position: number): EntryView => ({
    entry_id: e.id,
    position,
    status: e.status,
    scheduled_start: `${e.start}:00`,
    scheduled_end: e.end ? `${e.end}:00` : null,
    estimated_time: `${date}T${e.start}:00`,
    checked_in: e.checkedIn,
    ...(full
      ? { appointment_id: e.appointmentId, patient_id: e.patientId, patient_name: e.patientName }
      : viewer
        ? { is_mine: e.patientId === viewer.user.id }
        : {}),
  });
  const waiting = entries.filter((e) => e.status === "WAITING").map((e, i) => view(e, i + 1));
  return {
    queue_id: q?.id ?? null,
    type,
    doctor_id: type === "DOCTOR" ? ownerId : null,
    resource_id: type === "RESOURCE" ? ownerId : null,
    facility_id: q?.facilityId ?? null,
    date,
    waiting_count: waiting.length,
    current: entries.filter((e) => e.status !== "WAITING").map((e) => view(e, 0)),
    waiting,
    updated_at: new Date().toISOString(),
  };
}
