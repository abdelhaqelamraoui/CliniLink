/** Medical Records Service. */
import { mock, mockError } from "./client";
import { reports } from "./mock-data";
import type { MedicalReport, ReportDraft } from "./types";
import type { Session } from "../session";

/** TODO(api): apiFetch<MedicalReport[]>("/reports/me", { token }) */
export async function listMyReports(_session: Session): Promise<MedicalReport[]> {
  return mock(reports.filter((r) => r.patientName === "Amine Rahmani"));
}

/** TODO(api): apiFetch<MedicalReport[]>(`/reports?doctor_id=${doctorId}`, { token }) (not under /doctors/: the gateway sends those to doctor-availability-service) */
export async function listDoctorReports(_session: Session, _doctorId: string): Promise<MedicalReport[]> {
  return mock(reports.filter((r) => r.specialty === "cardiology"));
}

/** Only the patient, the author and authorised staff get it (403 otherwise). TODO(api): apiFetch<MedicalReport>(`/reports/${id}`, { token }) */
export async function getReport(_session: Session, id: string): Promise<MedicalReport | null> {
  return mock(reports.find((r) => r.id === id) ?? null);
}

/** TODO(api): apiFetch<MedicalReport>("/reports", { method: "POST", body: draft, idempotencyKey, token }) */
export async function createReport(_session: Session, draft: ReportDraft): Promise<MedicalReport> {
  if (!draft.diagnosis.trim()) return mockError(400, "VALIDATION_FAILED", "The diagnosis is required.");
  return mock({
    ...draft, id: crypto.randomUUID(), patientName: "", doctorName: "Dr. Sara Haddad", specialty: "cardiology" as const,
    date: new Date().toISOString().slice(0, 19),
  });
}
