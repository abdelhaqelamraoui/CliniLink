/**
 * Display names for queue owners. TODO(api): queues only carry ids; fetch the names from the
 * Doctor & Facility Service (getDoctor / listResources) and cache them.
 */
import { doctorName, resources } from "./api/mock-data";
import type { QueueSnapshot } from "./api/types";

export function queueOwnerName(q: Pick<QueueSnapshot, "doctor_id" | "resource_id">): string {
  if (q.doctor_id) return doctorName(q.doctor_id);
  return resources.find((r) => r.id === q.resource_id)?.name ?? "";
}
