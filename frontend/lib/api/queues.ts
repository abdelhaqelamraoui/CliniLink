/**
 * Queue & Resource Management Service (queue-resource-service), through the API gateway.
 * Endpoints and shapes: queue-resource-service/contracts/openapi.yaml.
 */
import { WS_BASE_URL, apiFetch } from "./client";
import { listAllDoctors, listResources } from "./doctors";
import { addDays, todayIso } from "./mock-data";
import type { EntryStatus, EntryView, MyQueueEntry, QueueSnapshot, QueueType } from "./types";
import type { Session } from "../session";

export async function getDoctorQueue(session: Session, doctorId: string, date = todayIso()): Promise<QueueSnapshot> {
  return apiFetch<QueueSnapshot>(`/queues/doctors/${doctorId}?date=${date}`, { token: session.accessToken });
}

export async function getResourceQueue(session: Session, resourceId: string, date = todayIso()): Promise<QueueSnapshot> {
  return apiFetch<QueueSnapshot>(`/queues/resources/${resourceId}?date=${date}`, { token: session.accessToken });
}

/** The caller's own places in today's and upcoming queues. */
export async function getMyQueues(session: Session): Promise<MyQueueEntry[]> {
  return apiFetch<MyQueueEntry[]>("/queues/me", { token: session.accessToken });
}

/**
 * Every queue of the day, for the back-office board. The queue service has no list endpoint, so
 * this asks for the queue of each doctor and resource.
 * Doctors come from doctor-availability-service (active ones only: the others take no
 * appointments); resources from listResources(), still mock data until queue-resource-service
 * offers /resources.
 */
export async function listQueues(session: Session, date = todayIso()): Promise<QueueSnapshot[]> {
  const [doctors, resources] = await Promise.all([listAllDoctors(session), listResources()]);
  const owners: [QueueType, string][] = [
    ...doctors.filter((d) => d.active).map((d) => ["DOCTOR", d.id] as [QueueType, string]),
    ...resources.map((r) => ["RESOURCE", r.id] as [QueueType, string]),
  ];
  return Promise.all(owners.map(([type, id]) =>
    type === "DOCTOR" ? getDoctorQueue(session, id, date) : getResourceQueue(session, id, date)));
}

/** 409 QUEUE_EMPTY when nobody waits. */
export async function callNext(session: Session, queueId: string): Promise<{ called: EntryView; queue: QueueSnapshot }> {
  return apiFetch(`/queues/${queueId}/call-next`, { method: "POST", token: session.accessToken });
}

/** 409 INVALID_TRANSITION for moves outside ALLOWED_TRANSITIONS. */
export async function changeEntryStatus(session: Session, queueId: string, entryId: string, status: EntryStatus): Promise<QueueSnapshot> {
  return apiFetch<QueueSnapshot>(`/queues/${queueId}/entries/${entryId}`, { method: "PATCH", body: { status }, token: session.accessToken });
}

/**
 * Live updates (public, anonymized) over the gateway's WebSocket route, for patients and
 * waiting-room screens. The server sends a full snapshot on connect and after every change.
 * Reconnects with backoff. Returns a function that stops listening.
 */
export function subscribeToQueue(type: QueueType, ownerId: string, date: string, onSnapshot: (s: QueueSnapshot) => void): () => void {
  const url = `${WS_BASE_URL}/queues/${type === "DOCTOR" ? "doctors" : "resources"}/${ownerId}?date=${date}`;
  let socket: WebSocket | null = null;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let delay = 1_000;
  let stopped = false;

  const connect = () => {
    socket = new WebSocket(url);
    socket.onopen = () => { delay = 1_000; };
    socket.onmessage = (message) => {
      try {
        onSnapshot(JSON.parse(message.data as string) as QueueSnapshot);
      } catch {
        /* not a snapshot: ignore */
      }
    };
    socket.onclose = () => {
      if (stopped) return;
      retry = setTimeout(connect, delay);
      delay = Math.min(delay * 2, 30_000);
    };
  };
  connect();
  return () => {
    stopped = true;
    clearTimeout(retry);
    socket?.close();
  };
}

export const tomorrowIso = () => addDays(todayIso(), 1);
